# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Full screen for IngeTrazo's main window, from the Extensions menu (F11
when the host has not taken it) or a controller button: the window over
the whole screen with only the model showing.

IngeTrazo 0.6.5.1 has F11 only on views detached into their own window;
the main window has no full screen of its own. Its "clean screen"
(Window ▸ Clean screen, Ctrl+0) folds away the toolbars, panels and menu
bar and brings them back exactly as they were; full screen turns it on
too, so only the model and the status bar remain. Leaving full screen
turns clean screen off again — unless it was already on before — and puts
the window back maximized or normal, as it was. Leaving clean screen
(Ctrl+0 or its «Exit clean screen» button) while in full screen leaves
full screen as well, so the workspace never comes back half restored.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject


class FullScreen(QObject):
    """Toggles ``window`` in and out of full screen and keeps a checkable
    menu ``action`` (optional) in step, whoever changed the state."""

    def __init__(self, window, action=None) -> None:
        super().__init__(window)
        self.window = window
        self.action = action
        self._was_maximized = True
        #: Clean screen was turned on by entering full screen (not by the
        #: user before), so leaving full screen turns it off again.
        self._clean_by_us = False
        clean = self._clean_action()
        if clean is not None:
            clean.toggled.connect(self._on_clean_toggled)
        # On the main window only, never on the whole application.
        window.installEventFilter(self)
        self.sync()

    def _clean_action(self):
        """The host's Window ▸ Clean screen action (an internal), or None
        on a host without it: full screen then keeps the bars."""
        return getattr(self.window, "_act_clean_screen", None)

    def toggle(self) -> None:
        if self.window.isFullScreen():
            self.leave()
        else:
            self.enter()

    def enter(self) -> None:
        w = self.window
        self._was_maximized = w.isMaximized()
        clean = self._clean_action()
        if clean is not None and not clean.isChecked():
            self._clean_by_us = True
            clean.setChecked(True)
        w.showFullScreen()
        self.sync()

    def leave(self) -> None:
        w = self.window
        clean = self._clean_action()
        by_us, self._clean_by_us = self._clean_by_us, False
        if by_us and clean is not None and clean.isChecked():
            clean.setChecked(False)
        if w.isFullScreen():
            if self._was_maximized:
                w.showMaximized()
            else:
                w.showNormal()
        self.sync()

    def _on_clean_toggled(self, on: bool) -> None:
        """The user left clean screen while full screen had turned it on:
        leave full screen too."""
        if not on and self._clean_by_us and self.window.isFullScreen():
            self.leave()

    def sync(self) -> None:
        if self.action is not None:
            self.action.setChecked(self.window.isFullScreen())

    def eventFilter(self, obj, ev) -> bool:  # noqa: N802 — Qt override
        if obj is self.window and ev.type() == QEvent.WindowStateChange:
            self.sync()
        return False
