# Gamepad Navigation

Walk through a model, look around, orbit and step through the scenes with
a game controller: a PS4 DualShock 4, or any Xbox-type controller. Works
whatever tool is active, only while IngeTrazo's window is in front.

- Plugin ID: `gamepad_nav`
- Version: 0.2.0
- IngeTrazo: 0.6.4.2 or later (tested with 0.6.5.1)
- Licence: GPL-3.0-or-later

## Layout

| Control | Without Orbit held | With Orbit (R1) held |
|---|---|---|
| Left stick | Walk forward / back, step sideways (strafe) | **Mode B**: circle round the pivot at the same height (left/right); come closer / back off (up/down) |
| Right stick | Look around (the eye stays put) | **Mode A**: orbit round the pivot on all sides (left/right, over/under) |
| R2 / L2 | Fly up / down | Come closer to / back off from the pivot |
| L1 (hold) | Run (3 × walking speed) | — |
| L3 (click) | Through walls on/off | — |
| D-pad ← / → | Previous / next scene (with the document's transition) | |
| Options | Open the settings | |
| Share | Full screen on/off | |

- **Walking** follows IngeTrazo's First Person tool: walls stop you, stairs
  and ramps are climbed, the eye keeps its height above the floor (Walk's
  «Eye height»). The first step from a high orbit view brings the eye down
  to that height. With "through walls" on, the walk is a free flight.
- **The orbit pivot** is the model point at the centre of the view at the
  moment Orbit is pressed. When the centre shows only sky, it is the
  camera's target. A small ring marks it while Orbit is held.
- Stick right / up moves **you** right / up round the pivot (the model
  seems to turn the other way). The settings invert either axis.
- A stick pushed during a scene transition stops the transition.

The orbit, run, through-walls, scene, settings and full screen buttons can be
reassigned in **Extensions ▸ Game controller settings…**: pick a button in
the list, or click **Press…** and press it. The same dialog sets the
walking, looking, orbit and approach speeds, the dead zone, and the
inversions. The sticks and triggers keep their roles.

**Extensions ▸ Game controller navigation** switches the controller off
and on (remembered). **Extensions ▸ Full screen** (F11, unless the host
already uses that key) shows only the model over the whole screen: the
window goes full screen and IngeTrazo's clean screen (Window ▸ Clean
screen) folds the toolbars, panels and menu bar away; the status bar
stays. Once more brings everything back as it was. The Share button does
the same. Ctrl+0 or the «Exit clean screen» button also leaves full
screen. All entries are found
with F3.

Why remapping is in the plugin and not left to DS4Windows: DS4Windows
(and its fork DS4Windows Nexus) exists only on Windows. On Linux and
macOS there is no standard remapping tool, so the plugin has its own
small one, the same on every system.
DS4Windows' own remapping still works on top of it on Windows.

## Running IngeTrazo with the plugin

### 1. Install the plugin

Use **Extensions ▸ Manage extensions…** if the plugin is in your catalogue.
Otherwise install it by hand:

1. Open **Extensions ▸ Open extensions folder**. Depending on the build,
   it is:
   - Linux, Flatpak: `~/.var/app/com.ingetrazo.IngeTrazo/data/ingetrazo/plugins/`
   - Linux, AppImage or source: `~/.local/share/ingetrazo/plugins/`
   - Windows: `%APPDATA%\ingetrazo\plugins\`
2. Put the `gamepad_nav` folder there (unzip the release `.zip`: it holds
   that one folder). The `tests` folder is not needed.
3. Restart IngeTrazo. **Extensions** now has **Game controller
   navigation** (ticked), **Game controller settings…** and **Full
   screen**; in some layouts they are in a **Gamepad Navigation** submenu.

Then set up the controller for your system, below, and check it in
**Extensions ▸ Game controller settings…**: the top line reads
«Controller: …» with its name, and «Held now:» lists the buttons you
press. The controller only moves the model while IngeTrazo's window is in
front.

### 2a. Linux

The Linux kernel drives a PS4 or Xbox-type controller itself, over USB or
Bluetooth: there is no extra program to run. The plugin reads
`/dev/input/js*`.

1. Connect the controller. By USB, use a data cable. By Bluetooth, hold
   **PS + Share** until the light bar flashes, then pair «Wireless
   Controller» in Settings ▸ Bluetooth.
2. Optional check, in a terminal: `jstest /dev/input/js0` (package
   `joystick`) shows the sticks and buttons moving.
3. **Flatpak build only** (the usual one on Ubuntu): the sandbox hides
   the controller from IngeTrazo, even when `jstest` sees it. Run once:

   ```bash
   flatpak override --user --device=input com.ingetrazo.IngeTrazo
   ```

   (Flatpak older than 1.15.6, see `flatpak --version`: use
   `--device=all` instead.) Then quit and restart IngeTrazo. Without it,
   the plugin says so in the status bar and shows this command. To undo:
   `flatpak override --user --nodevice=input com.ingetrazo.IngeTrazo`.
4. Start IngeTrazo as usual (menu, or `flatpak run com.ingetrazo.IngeTrazo`).

Other builds:

- **AppImage and source installs** need nothing more. Your user must be
  able to read `/dev/input/js*`; desktop distributions allow it for the
  logged-in user, otherwise add yourself to the `input` group and log in
  again.
- **Snap build**: cannot read controllers (IngeTrazo's snap 0.6.5.1 does
  not declare the `joystick` interface). Use the Flatpak or the AppImage.

### 2b. Windows, PS4 controller with DS4Windows Nexus

Windows programs read game controllers through XInput, which knows only
Xbox controllers. DS4Windows Nexus reads the PS4 controller and presents
it to Windows as a virtual Xbox 360 controller, which the plugin reads.
An Xbox controller needs none of this: plug it in and start IngeTrazo.

1. Install **DS4Windows Nexus** (Windows 10 build 19041 or later, or
   Windows 11, x64) from <https://ds4-windows.com/download/>:
   - With the .NET 10 Desktop Runtime already installed, the
     «Windows x64 ZIP»: extract the whole folder and run `DS4Windows.exe`.
   - Otherwise the «First-run bundle»: extract the whole folder and run
     `First Run.cmd`, which installs the runtime first.

   Do not run it from inside the ZIP. The builds are unsigned, so Windows
   SmartScreen may ask for confirmation.
2. Follow the first-run guided setup. It installs **VIIPER / USB-IP**,
   the virtual controller driver; restart Windows if it asks to, before
   going on.
3. Connect the PS4 controller by USB (data cable) or Bluetooth (hold
   **PS + Share**, then pair «Wireless Controller» in Windows' Bluetooth
   settings). Select it in Nexus' sidebar; start the Nexus service if it
   is stopped.
4. In the controller's profile, set the virtual controller (**Emulated
   Controller**) to **Xbox 360**. A DualShock 4 or DualSense output is not
   seen by the plugin.
5. Optional: if the profile turns the touchpad into a mouse, switch that
   off, or brushing the touchpad moves the pointer while you navigate.
6. Leave Nexus running, then start IngeTrazo. Each time after, start
   Nexus (or let it start with Windows) before using the controller.

Good to know:

- Run one controller mapper at a time: close the original DS4Windows,
  Steam (or turn Steam Input off) and similar tools while Nexus runs.
- Nexus' remapping works on top of the plugin's own button assignments.
- The plugin uses the first Xbox controller Windows reports (slots 1–4).
  The PS button works only if the virtual controller reports the Xbox
  Guide button; the default assignments do not use it.

### macOS (untested)

The plugin reads a DualShock 4 directly over HID, through the `hid` module
that IngeTrazo's macOS build ships for 3D mice. Connect the controller by
USB or Bluetooth. A DualSense (PS5) or an Xbox controller is not read on
macOS in this version.

## Permissions

- **Windows — ctypes**: loads the system's XInput DLL (`xinput1_4.dll`,
  or an older XInput) and calls `XInputGetState` / `XInputGetStateEx`. It
  only reads the controller's state: no vibration, no writes.
- **Linux — filesystem, read-only**: opens `/dev/input/js*` and reads
  `/sys/class/input/js*/device/name` to recognise the controller; checks
  whether `/.flatpak-info` exists, to tell a Flatpak sandbox apart.
- **macOS — HID**: opens the DualShock 4 (Sony vendor ID, DS4 product IDs
  only) for reading.
- **Settings**: kept in IngeTrazo's own per-user settings store under
  `plugins/gamepad_nav/`. Nothing is written into the model.
- No network, no subprocesses.

The extensions catalogue's checker flags the `ctypes` import; the line
above is why it is there.

## Internals used

The plugin uses the documented `setup(app)` API (`add_menu_action`,
`add_overlay`, `on_document_changed`) plus these IngeTrazo internals:

- `tools.walkthrough`: `eye_height`, `_blocked`, `_follow_floor` and the
  `WalkTool.CLEARANCE` / `KNEE` / `STEP_UP` constants: the Walk tool's
  rules for walls, stairs and eye height. Without them the walk is a free
  flight.
- `viewport.camera` (`core.camera.OrbitCamera`): `turn`, `move_eye`,
  `look_from`, `orbit_about`, `eye`, `forward`, `target`, `part_locked`.
  A view locked in Camera Settings stays locked.
- `viewport.ray_distance` to find the orbit pivot; `viewport.flash_status`
  and `measurementChanged` / `_measurement_text` for the status bar and the
  Measurements box.
- `window.step_scene(±1)` for the scenes (Camera ▸ Next / Previous Scene),
  falling back to `window.tray.scenes.show_view` on older hosts;
  `window.scene_player.is_active()` / `cancel()` to stop a transition.
- `window.isActiveWindow()`, so a controller used in another program does
  not move the model.
- The main window's `showFullScreen` / `showMaximized` / `showNormal`
  (plain Qt) for full screen, with an event filter on that window only,
  and `window._act_clean_screen` (Window ▸ Clean screen) to fold the bars
  and panels away. Without that action, full screen keeps them.

## Files

- `__init__.py`: header, menu entries, pivot marker
- `controller.py`: the polling loop (60 Hz with a controller, a search
  every 2 s without), button presses
- `navigation.py`: what the sticks do to the camera
- `backends.py`: XInput, Linux joystick device, macOS HID
- `pad.py`: the controller state, dead zone and response curve
- `settings.py`: settings, defaults, storage
- `ui.py`: the settings dialog
- `fullscreen.py`: full screen for the main window
- `texts.py`, `i18n/`: translations (en, es, fr)

## Tests

```bash
INGETRAZO_ROOT=<IngeTrazo checkout> QT_QPA_PLATFORM=offscreen \
  python -m pytest gamepad_nav/tests -q -c gamepad_nav/tests/pytest.ini
```

The parsers, dead zones and settings are tested without IngeTrazo. The
navigation tests drive IngeTrazo's real camera over a ground plane. The
last test loads the plugin through IngeTrazo's discovery and sets it up in
the real main window, offscreen.
