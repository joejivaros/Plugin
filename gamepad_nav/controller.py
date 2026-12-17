# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The loop: read the controller about sixty times a second, act on button
presses, move the camera of the project in front.

Nothing moves unless IngeTrazo's main window is the active one, so a
controller used in another program does not steer the model behind it.
Without a controller the loop only looks for one every two seconds.
"""
from __future__ import annotations

import logging
import sys
import time
from dataclasses import replace

from PySide6.QtCore import QObject, QTimer, Signal

from . import settings as settings_mod
from .backends import platform_backend
from .navigation import Navigator
from .pad import PadState
from .texts import t

log = logging.getLogger("ingetrazo.plugins")

TICK_MS = 16
SEARCH_MS = 2000
#: How long the "cannot see the controller" message stays in the status bar.
PROBLEM_FLASH_MS = 15000


def no_controller_hint(problem: str) -> str:
    """What to tell the user when no controller is read."""
    if problem == "flatpak":
        return t("IngeTrazo runs as a Flatpak and its sandbox hides game "
                 "controllers. Run once in a terminal: flatpak override "
                 "--user --device=input com.ingetrazo.IngeTrazo (Flatpak "
                 "older than 1.15.6: --device=all), then restart "
                 "IngeTrazo.")
    if problem == "permission":
        return t("A controller is there but cannot be read: your user needs "
                 "read access to /dev/input/js*.")
    if sys.platform == "win32":
        return t("No controller found. For a PS4 controller, start "
                 "DS4Windows (it shows the controller to Windows as an "
                 "Xbox controller).")
    if sys.platform.startswith("linux"):
        return t("No controller found. Connect it by USB or Bluetooth.")
    return t("No controller found. Connect a PS4 controller by USB or "
             "Bluetooth.")


class Controller(QObject):
    #: A new reading (PadState), for the settings dialog's live view.
    reading = Signal(object)
    #: Connected / disconnected / enabled changed.
    status_changed = Signal()

    def __init__(self, app, parent=None) -> None:
        super().__init__(parent)
        self.app = app
        self.settings = settings_mod.load(settings_mod.qsettings())
        self.backend = platform_backend()
        self.navigator = Navigator()
        self.connected = False
        #: Set by the settings dialog while it waits for a button to assign:
        #: presses then go to it and do nothing else.
        self.capturing = False
        self._held: frozenset = frozenset()
        self._last_t: float | None = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self.on_settings_open = None      # set by setup(): opens the dialog
        self.on_full_screen = None        # set by setup(): toggles it
        #: The last problem told to the user, so it is told only once.
        self._told_problem = ""

    # ---- Life cycle ------------------------------------------------------------
    def start(self) -> None:
        if self.backend is None or not self.settings.enabled:
            return
        self._timer.setInterval(TICK_MS if self.connected else SEARCH_MS)
        self._timer.start()
        if not self.connected:
            QTimer.singleShot(0, self._tick)

    def stop(self) -> None:
        self._timer.stop()
        self._disconnect()

    def set_enabled(self, on: bool) -> None:
        if on == self.settings.enabled:
            return
        self.apply_settings(replace(self.settings, enabled=on))

    def apply_settings(self, new: "settings_mod.Settings") -> None:
        """Use and remember new settings."""
        was = self.settings.enabled
        self.settings = new
        settings_mod.save(settings_mod.qsettings(), new)
        if new.enabled and not was:
            self.start()
        elif was and not new.enabled:
            self.stop()
        self.status_changed.emit()

    def device_name(self) -> str:
        return getattr(self.backend, "device_name", "") if self.connected \
            else ""

    def problem(self) -> str:
        """``"permission"`` when a controller exists but cannot be read
        (Linux), else ``""``."""
        return getattr(self.backend, "problem", "")

    def _disconnect(self) -> None:
        if self.backend is not None:
            self.backend.close()
        was = self.connected
        self.connected = False
        self._held = frozenset()
        self.navigator.pivot = None
        self._last_t = None
        if was:
            self.status_changed.emit()

    # ---- One tick --------------------------------------------------------------
    def _tick(self) -> None:
        try:
            self._tick_inner()
        except Exception:  # noqa: BLE001 — never let a tick break the app
            log.exception("gamepad_nav: controller tick failed")
            self.stop()
            self.status_changed.emit()

    def _tick_inner(self) -> None:
        if self.backend is None:
            return
        if not self.connected:
            if not self.backend.open():
                self._tell_problem()
                return
            self.connected = True
            self._timer.setInterval(TICK_MS)
            self.status_changed.emit()
        state = self.backend.read()
        if state is None:
            self._disconnect()
            self._timer.setInterval(SEARCH_MS)
            return
        self.reading.emit(state)
        presses = state.buttons - self._held
        self._held = state.buttons
        now = time.perf_counter()     # monotonic() ticks only every ~16 ms on Windows
        dt = 0.0 if self._last_t is None else now - self._last_t
        self._last_t = now
        window = self.app.window
        if self.capturing or window is None or not window.isActiveWindow():
            self.navigator.pivot = None
            return
        for button in presses:
            self._press(button)
        self._move(state, dt)

    def _move(self, state: PadState, dt: float) -> None:
        vp = self.app.viewport
        if vp is None or dt <= 0.0:
            return
        if not self.navigator.step(vp, state, self.settings, dt):
            return
        player = getattr(self.app.window, "scene_player", None)
        active = getattr(player, "is_active", None)
        if callable(active) and active():
            player.cancel()               # the user took the camera back
        emit = getattr(vp, "measurementChanged", None)
        if emit is not None and hasattr(vp, "_measurement_text"):
            emit.emit(vp._measurement_text())
        vp.update()

    # ---- Buttons ---------------------------------------------------------------
    def _press(self, button: str) -> None:
        action = next((a for a, b in self.settings.buttons.items()
                       if b == button), None)
        if action == "prev_scene":
            self.step_scene(-1)
        elif action == "next_scene":
            self.step_scene(1)
        elif action == "toggle_walls":
            nav = self.navigator
            nav.through_walls = not nav.through_walls
            self.flash(t("Game controller: through walls and floors")
                       if nav.through_walls else
                       t("Game controller: walls and floors stop you"))
        elif action == "full_screen" and self.on_full_screen is not None:
            QTimer.singleShot(0, self.on_full_screen)
        elif action == "settings" and self.on_settings_open is not None:
            # After this tick: a dialog opened from inside it would make
            # the window inactive mid-tick.
            QTimer.singleShot(0, self.on_settings_open)

    def step_scene(self, step: int) -> None:
        """The next (1) or previous (-1) scene, the way Camera ▸ Next Scene
        goes there (with the document's transition)."""
        window = self.app.window
        stepper = getattr(window, "step_scene", None)
        views = list(getattr(self.app.scene, "saved_views", []) or [])
        if not views:
            self.flash(t("This model has no scenes."))
            return
        self.navigator.pivot = None
        if callable(stepper):
            stepper(step)
            return
        # Older hosts: through the Scenes panel, in list order.
        scenes = getattr(getattr(window, "tray", None), "scenes", None)
        show = getattr(scenes, "show_view", None)
        if callable(show):
            self._fallback_index = (getattr(self, "_fallback_index", -1)
                                    + step) % len(views)
            show(views[self._fallback_index])

    def _tell_problem(self) -> None:
        """A controller that cannot be reached for a known reason (Flatpak
        sandbox, permissions): say so once in the log and the status bar,
        rather than staying silent."""
        problem = self.problem()
        if not problem or problem == self._told_problem:
            return
        self._told_problem = problem
        hint = no_controller_hint(problem)
        log.warning("gamepad_nav: %s", hint)
        self.flash(hint, PROBLEM_FLASH_MS)
        self.status_changed.emit()

    def flash(self, text: str, ms: int = 3000) -> None:
        vp = self.app.viewport
        flash = getattr(vp, "flash_status", None)
        if callable(flash):
            flash(text, ms)
        elif self.app.window is not None:
            self.app.window.statusBar().showMessage(text, ms)
