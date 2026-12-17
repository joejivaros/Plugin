# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The settings dialog: whether the controller drives the camera, the
speeds, the dead zone, the inversions, and which button does what (picked
from a list or by pressing it). One instance, non-modal, parented to the
main window."""
from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QGridLayout, QGroupBox, QLabel, QPushButton,
    QVBoxLayout)

from .controller import no_controller_hint
from .pad import BUTTONS
from .settings import ACTIONS, RANGES, Settings
from .texts import t

CAPTURE_MS = 5000


def button_labels() -> dict:
    """How each button is named to the user."""
    return {
        "cross": t("Cross ✕"), "circle": t("Circle ○"),
        "square": t("Square □"), "triangle": t("Triangle △"),
        "l1": "L1", "r1": "R1", "l2": "L2", "r2": "R2", "l3": "L3",
        "r3": "R3", "share": t("Share"), "options": t("Options"),
        "ps": t("PS button"),
        "dpad_up": t("D-pad up"), "dpad_down": t("D-pad down"),
        "dpad_left": t("D-pad left"), "dpad_right": t("D-pad right"),
    }


def action_labels() -> dict:
    return {
        "orbit": t("Orbit (hold)"),
        "run": t("Run (hold)"),
        "toggle_walls": t("Through walls on/off"),
        "prev_scene": t("Previous scene"),
        "next_scene": t("Next scene"),
        "full_screen": t("Full screen on/off"),
        "settings": t("Open these settings"),
    }


def help_text() -> str:
    return t(
        "Left stick: walk forward, back and sideways. Right stick: look "
        "around. R2 / L2: fly up / down.\n"
        "Hold Orbit: the right stick turns round the point at the centre "
        "of the view on all sides, the left stick round it at the same "
        "height (up and down come closer and back off); R2 / L2 come "
        "closer and back off.")


class SettingsDialog(QDialog):
    def __init__(self, controller, title: str, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("gamepad_nav_settings")
        self.setWindowTitle(title)
        self.controller = controller
        self._capture_action: str | None = None
        self._capture_held: frozenset = frozenset()
        self._capture_timer = QTimer(self)
        self._capture_timer.setSingleShot(True)
        self._capture_timer.timeout.connect(self._end_capture)

        root = QVBoxLayout(self)
        self.status = QLabel()
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.enabled = QCheckBox(t("Drive the camera with the game "
                                   "controller"))
        root.addWidget(self.enabled)

        speeds = QGroupBox(t("Speeds"))
        form = QFormLayout(speeds)
        self.spins = {}
        for key, label, suffix, decimals in (
                ("walk_speed", t("Walking speed:"), " m/s", 1),
                ("look_speed", t("Looking speed:"), " °/s", 0),
                ("orbit_speed", t("Orbit speed:"), " °/s", 0),
                ("zoom_speed", t("Approach speed:"), "", 1),
                ("dead_zone", t("Dead zone:"), " %", 0)):
            spin = QDoubleSpinBox()
            lo, hi = RANGES[key]
            scale = 100.0 if key == "dead_zone" else 1.0
            spin.setRange(lo * scale, hi * scale)
            spin.setDecimals(decimals)
            spin.setSuffix(suffix)
            self.spins[key] = (spin, scale)
            form.addRow(label, spin)
        self.invert_look_y = QCheckBox(t("Invert looking up and down"))
        self.invert_orbit_x = QCheckBox(t("Invert orbit left and right"))
        self.invert_orbit_y = QCheckBox(t("Invert orbit up and down"))
        for box in (self.invert_look_y, self.invert_orbit_x,
                    self.invert_orbit_y):
            form.addRow(box)
        root.addWidget(speeds)

        buttons = QGroupBox(t("Buttons"))
        grid = QGridLayout(buttons)
        self.combos = {}
        self.capture_buttons = {}
        names = button_labels()
        for row, (action, label) in enumerate(action_labels().items()):
            combo = QComboBox()
            combo.addItem(t("(none)"), "")
            for b in BUTTONS:
                combo.addItem(names[b], b)
            combo.activated.connect(
                lambda _i, a=action: self._assign(a, self.combos[a]
                                                  .currentData()))
            press = QPushButton(t("Press…"))
            press.setToolTip(t("Then press the controller button to use."))
            press.clicked.connect(lambda _c=False, a=action:
                                  self._start_capture(a))
            grid.addWidget(QLabel(label), row, 0)
            grid.addWidget(combo, row, 1)
            grid.addWidget(press, row, 2)
            self.combos[action] = combo
            self.capture_buttons[action] = press
        self.held = QLabel()
        grid.addWidget(self.held, len(ACTIONS), 0, 1, 3)
        root.addWidget(buttons)

        helper = QLabel(help_text())
        helper.setWordWrap(True)
        root.addWidget(helper)

        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel
                               | QDialogButtonBox.RestoreDefaults)
        box.accepted.connect(self.accept)
        box.rejected.connect(self.reject)
        box.button(QDialogButtonBox.RestoreDefaults).clicked.connect(
            lambda: self.show_settings(Settings()))
        root.addWidget(box)

        self._draft = controller.settings
        controller.reading.connect(self._on_reading)
        controller.status_changed.connect(self._show_status)

    # ---- Showing -----------------------------------------------------------------
    def open_fresh(self) -> None:
        """Show the settings in use (drop any unsaved edit) and raise."""
        self.show_settings(self.controller.settings)
        self._show_status()
        self.show()
        self.raise_()
        self.activateWindow()

    def show_settings(self, s: Settings) -> None:
        self._draft = s
        self.enabled.setChecked(s.enabled)
        for key, (spin, scale) in self.spins.items():
            spin.setValue(getattr(s, key) * scale)
        self.invert_look_y.setChecked(s.invert_look_y)
        self.invert_orbit_x.setChecked(s.invert_orbit_x)
        self.invert_orbit_y.setChecked(s.invert_orbit_y)
        self._show_buttons()

    def _show_buttons(self) -> None:
        for action, combo in self.combos.items():
            i = combo.findData(self._draft.button_for(action))
            combo.setCurrentIndex(max(i, 0))

    def _show_status(self) -> None:
        c = self.controller
        if c.backend is None:
            text = t("Game controllers are not supported on this system.")
        elif c.connected:
            text = t("Controller: {name}", name=c.device_name())
        elif not c.settings.enabled:
            text = t("The controller is switched off.")
        else:
            text = no_controller_hint(c.problem())
        self.status.setText(text)

    def _on_reading(self, state) -> None:
        if not self.isVisible():
            return
        names = button_labels()
        held = ", ".join(names[b] for b in BUTTONS if b in state.buttons)
        self.held.setText(t("Held now: {buttons}", buttons=held or "—"))
        if self._capture_action is None:
            return
        new = [b for b in BUTTONS
               if b in state.buttons and b not in self._capture_held]
        self._capture_held = state.buttons
        if new:
            action = self._capture_action
            self._end_capture()
            self._assign(action, new[0])

    # ---- Editing -----------------------------------------------------------------
    def _assign(self, action: str, button: str) -> None:
        self._draft = self._draft.with_button(action, button or "")
        self._show_buttons()

    def _start_capture(self, action: str) -> None:
        self._end_capture()
        self._capture_action = action
        self._capture_held = frozenset(self.controller._held)
        self.controller.capturing = True
        self.capture_buttons[action].setText(t("Waiting…"))
        self._capture_timer.start(CAPTURE_MS)

    def _end_capture(self) -> None:
        if self._capture_action is not None:
            self.capture_buttons[self._capture_action].setText(t("Press…"))
        self._capture_action = None
        self.controller.capturing = False
        self._capture_timer.stop()

    def collect(self) -> Settings:
        """The settings as the dialog shows them."""
        values = {key: spin.value() / scale
                  for key, (spin, scale) in self.spins.items()}
        return replace(self._draft, enabled=self.enabled.isChecked(),
                       invert_look_y=self.invert_look_y.isChecked(),
                       invert_orbit_x=self.invert_orbit_x.isChecked(),
                       invert_orbit_y=self.invert_orbit_y.isChecked(),
                       **values)

    def accept(self) -> None:
        self._end_capture()
        self.controller.apply_settings(self.collect())
        super().accept()

    def reject(self) -> None:
        self._end_capture()
        super().reject()


def make_dialog(controller, title: str, parent) -> SettingsDialog:
    dlg = SettingsDialog(controller, title, parent)
    dlg.setWindowModality(Qt.NonModal)
    return dlg

