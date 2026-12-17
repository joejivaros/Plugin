# Changelog — Gamepad Navigation

All notable changes; newest first. Versions follow Semantic Versioning.

## 0.2.0 — 2026-12-17

* Linux, Flatpak build: the sandbox hides `/dev/input`, so the controller
  was never seen and nothing said why. The plugin now recognises this
  case and says once, in the status bar and the log, which command to
  run (`flatpak override --user --device=input com.ingetrazo.IngeTrazo`,
  `--device=all` before Flatpak 1.15.6). A controller that cannot be read
  for lack of permission is reported the same way.
* Full screen with only the model: Extensions ▸ Full screen (F11 when
  the host has not taken it), and a controller button (Share by default,
  reassignable). It also turns on IngeTrazo's clean screen (Window ▸ Clean
  screen), so the toolbars, panels and menu bar fold away; the status bar
  stays. Leaving it brings the workspace back as it was, and the window
  maximized or normal; clean screen stays on if it was on before.
  Leaving clean screen (Ctrl+0 or its exit button) leaves full screen
  too. Settings saved by 0.1.0 keep their buttons; if Share was
  already given to another action, full screen starts unassigned.
* README: step-by-step instructions to install the plugin and run it on
  Linux (Flatpak included) and on Windows with DS4Windows Nexus.
* Tested with IngeTrazo 0.6.5.1 (Flatpak) on Ubuntu.

## 0.1.0 — 2026-12-16

* First version. Left stick walks and strafes (walls, stairs and eye
  height as in Walk), right stick looks around, R2/L2 fly up and down,
  L1 runs, L3 switches "through walls".
* Orbit (hold R1) round the model point at the centre of the view:
  right stick on all sides (mode A) with R2/L2 closer and farther, left
  stick at the same height (mode B) with up/down closer and farther.
* D-pad left/right: previous/next scene with the document's transition.
* Settings dialog (Options button or Extensions ▸ Game controller
  settings…): speeds, dead zone, inversions, button assignments.
* Windows (XInput, with DS4Windows for a PS4 controller), Linux
  (`/dev/input/js*`), macOS (DualShock 4 over HID, untested).
* Tested with IngeTrazo 0.6.5.1 on Windows 11.
