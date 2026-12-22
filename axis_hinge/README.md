# Hinge on Axes

Gives a door, a lid, a drawer or a tray a hinge that turns about, or
slides along, the red, green or blue axis of the object's **own axes**. The
pivot is exactly where you put the axes' origin with IngeTrazo's Change
Axes.

- Plugin ID: `axis_hinge`
- Version: 0.1.0
- IngeTrazo: 0.6.6 or later (hinges are new in 0.6.6)
- Licence: GPL-3.0-or-later

## Why

IngeTrazo 0.6.6's Hinge presets (right-click ▸ Hinge ▸ Door, Lid, Drawer…)
place the hinge on the edge of the box that fits the whole object. Anything
that sticks out counts: a door with a handle 6 cm in front of it turns
about a line 6 cm in front of the leaf, not on the leaf's edge. Moving the
object's axes does not help, because the presets do not use them.

This plugin uses them: the pivot is the origin of the object's axes, the
axis one of its red, green or blue axes.

## How to use it

1. **Place the axes on the pivot.** Right-click the door (group or
   component) ▸ **Change Axes**, then three clicks, with the usual snaps:
   1. the pivot: for a door, a corner of the leaf on the hinge side (the
      bottom one, say), **not** on the handle;
   2. a point along the new red axis;
   3. a point giving the green direction.

   For a door, make one of the axes run along the hinge edge: for example
   click the top corner of the same edge in step 2, and red is the hinge
   line.
2. **Give the hinge.** Right-click the door ▸ **Hinge on axes** ▸
   - **Turn about the red / green / blue axis**: a door or a lid, 90°.
   - **Slide along the red / green / blue axis**: a drawer or a tray.
     The travel is 4/5 of the object's length along that axis (handle
     included).

   A single piece opens once to show what it does. That is a second undo
   step, as with the Hinge presets.
3. **Adjust it** with IngeTrazo's own Hinge menu, which works on this
   hinge like on any other: **Open / Close**, **How far it opens…**
   (degrees or metres), **Open to the other side**, **Remove the hinge**,
   and Extensions ▸ Hinge ▸ **Interact with a click**.

A component instance already has its own axes (its placement), so step 1
is needed only if they are not where the pivot is.

The submenu is shown when every selected object is a group or component
that is not locked and does not stand open. Close an open piece before
giving it a new hinge; the Hinge menu has the same rule. Each selected
piece turns about its own axes.

### Watch out: Change Axes after the hinge

In IngeTrazo 0.6.6, **Change Axes on an object that already has a hinge
moves the hinge** along with the new axes: the hinge is stored in the
object's axes, and Change Axes does not carry it over. So set the axes
first and the hinge second. If you change the axes later, give the hinge
again.

## Without this plugin

For a turn, IngeTrazo 0.6.6 can already do it by itself: right-click ▸
Hinge ▸ **Turn about an axis of two clicks…**, then click the two ends of
the hinge edge. This plugin adds slides along a chosen axis, and pivots
kept with the object's axes.

## Permissions

None. The plugin only edits the model, through IngeTrazo's undo history.
The hinge is IngeTrazo's own record (`group.ext["hinge"]`), saved in the
`.igz` like any hinge.

## Internals used

The documented `setup(app)` API (`add_context_menu`) plus these IngeTrazo
0.6.6 internals:

- `core.hinges`: `make_hinge`, `hinge_of`, `set_hinge_command`,
  `toggle_command`: the hinge record and its undo steps.
- `views.swing.Swing`: the opening animation the Hinge menu uses.
- `core.group`: `group_frame`, `frame_axes`, `placement_points`: the
  object's axes in the world and its points.
- `viewport.history.execute`, `viewport.notify_scene_changed`.

## Files

- `__init__.py`: header, the right-click submenu
- `ops.py`: the hinge from the axes, giving it, showing it
- `texts.py`, `i18n/`: translations (en, es, fr)

## Tests

```bash
INGETRAZO_ROOT=<IngeTrazo 0.6.6 checkout> QT_QPA_PLATFORM=offscreen \
  python -m pytest axis_hinge/tests -q -c axis_hinge/tests/pytest.ini
```

A door with a handle, its axes set with IngeTrazo's own `ChangeAxesCommand`,
turns about the leaf's edge. A drawer slides 4/5 of its depth. Undo,
component instances, refusals and the host menu's flip are also covered.
The last test loads the plugin through IngeTrazo's discovery in the real
main window, offscreen, next to the bundled Hinges extension.
