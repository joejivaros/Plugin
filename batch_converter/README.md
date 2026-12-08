# Batch Converter

Converts a whole folder of 3D files into IngeTrazo `.igz` documents, using
**IngeTrazo's own importers**, so every file comes out as **File ▸
Import** followed by **Save** would make it.

One folder, two ways to run it:

- **as an IngeTrazo extension**: **Extensions ▸ Batch Converter…** (also
  found with F3). Nothing else to install.
- **as a stand-alone app**, beside an IngeTrazo source checkout:
  `batch_converter/run.sh`, or `python -m batch_converter` from the folder
  that holds `batch_converter`.

- Plugin ID: `batch_converter` · Version: 0.2.0 · License: GPL-3.0-or-later
- Date: December 8 2026
- IngeTrazo ≥ 0.6.4; tested with 0.6.4.2 on Linux.
- Author: G. Andreotti · Contact: https://github.com/joejivaros
- Developed with the assistance of Claude AI, Opus 5.5

## What it converts

| Source | Notes |
|---|---|
| SKP, SketchUp | Geometry, components, materials, textures, tags and scenes. A file IngeTrazo's own `.skp` reader cannot read is reported as failed, with IngeTrazo's advice: export it from SketchUp as COLLADA or OBJ, then convert that. |
| DAE, COLLADA | |
| GLB / glTF | `.glb` and `.gltf` |
| OBJ, Wavefront | The file records no unit. By default it is **guessed from each file's size**, as IngeTrazo's Import OBJ preselects it: a file too big to be in metres is read in centimetres (over 200 units) or millimetres (over 20 000), any other in metres. Or choose one unit for the whole batch. Materials from the `.mtl`. |
| STL | The file records no unit: choose it (default millimetres). **Mesh simplification** as in IngeTrazo's Import STL: none, coplanar triangles merged on the XY, XZ and YZ planes (the default), or every coplanar surface. |
| DXF, AutoCAD | Each drawing's unit is measured from its content, as IngeTrazo suggests it; the batch's unit is used only when a drawing gives no answer. **Create faces from closed planar outlines** is off by default, as in IngeTrazo. A drawing with nothing importable (only texts, say) counts as "no geometry". |
| DWG, AutoCAD | Like DXF, through LibreDWG's `dwg2dxf`. Greyed out when `dwg2dxf` is not installed. |

Formats IngeTrazo cannot import on this computer (a missing package or
`dwg2dxf`) are greyed out in the list, with the reason in their tooltip.

A model in survey coordinates (kilometres from the origin) is moved near
the origin by IngeTrazo's importer, as File ▸ Import does; the log gives
the offset for each such file.

## Use

1. **Sources**: the folder holding the files; pick the type in the list.
   **Include sub-folders** converts every folder below it too.
2. **Destination**: where the `.igz` files go. The destination gets the
   same folders as the source: `Source/Kitchen/bbq.skp` becomes
   `Destination/Kitchen/bbq.igz`. Folders are created only for files
   that convert.
3. The questions IngeTrazo's import dialog would ask for that format
   (unit, simplification, faces) appear under the folders.
4. Before you press **Run**, the window shows how many files there are,
   the space they will need and the free space at the destination.
5. **Run**. The progress bar and the counter (`5/23`) follow the files;
   **Estimated time** and **Space needed at destination** are recalculated
   after each file from the files already converted.
6. **Cancel** stops after the file being converted (a half-written file
   is never left behind: IngeTrazo's save writes a temporary file and
   renames it). When nothing runs, Cancel closes the window.
7. At the end, a summary: converted, failed, no geometry, already
   converted. **Open destination when completed** opens the destination
   folder in the file manager.

**Save a picture of the model in each file** (on by default): IngeTrazo
0.6 stores a picture in each document, which file managers and My Library
show in place of the document icon. Save renders it with OpenGL; the
converter draws it the way IngeTrazo draws its component icons (every
face seen from one corner, a plain light), so it needs no OpenGL and
works in the stand-alone app too.

**Clean models after import** (off by default) cleans each model with the
Cleaning extension, with its default options, before saving it. Inside
IngeTrazo it uses the Cleaning extension IngeTrazo loaded. The stand-alone
app looks for it in IngeTrazo's extensions folder
(`~/.local/share/ingetrazo/plugins/cleaning` on Linux,
`%APPDATA%\ingetrazo\plugins\cleaning` on Windows), the checkout's
`plugins/`, and `../Plugin/`. One disabled in Extensions ▸ Manage
extensions… is not used.

### Running it again

A file whose `.igz` already exists is **skipped**, so you can run the same
batch again after a Cancel or after fixing a failed file: only what is
missing is converted. To convert a file again, delete its `.igz` first.

### When a file fails

The batch goes on with the next file. The summary lists the failures, and
a log is written into the destination folder,
`batch-conversion-<date>_<time>.log`: the options, every file with its
result, the time it took, its size and the unit it was read in, the
failures with their reason, and IngeTrazo's own messages.

A file with no geometry (an empty SketchUp template) writes nothing and is
listed apart.

## The extension and the stand-alone app

|  | Extension | Stand-alone |
|---|---|---|
| Start | Extensions ▸ Batch Converter… | `batch_converter/run.sh` |
| IngeTrazo used | the one running | a source checkout |
| Converts | inside IngeTrazo | in a worker process |
| Language | IngeTrazo's | the system's |
| Settings | IngeTrazo's, under `plugins/batch_converter/` | `~/.config/batch_converter/` |

**Inside IngeTrazo**, the converter's window is a window of its own: you
can keep modelling while a batch runs, and the open projects are never
touched (each file is converted into a scene of its own). An installed
IngeTrazo has no Python to start a separate process with, so the files
are converted inside IngeTrazo, the way File ▸ Import works: the window
keeps painting and Cancel stays clickable, but it may pause for a moment
on a big model (under half a second on the 20 SketchUp files of the
tests). If a file crashes the importer outright, it takes IngeTrazo down
with it, as importing that file would; for large, untrusted batches the
stand-alone app is safer.

**The stand-alone app** converts in a worker process: the window never
pauses, each model's memory is given back, and a file that crashes the
importer is reported failed while a new worker carries on with the rest.

## Install

### As an extension

Copy the `batch_converter` folder into IngeTrazo's extensions folder
(**Extensions ▸ Open plugins folder**), or install the release `.zip`
from **Extensions ▸ Manage extensions… ▸ Sources…** (a local folder), and
restart IngeTrazo. It uses only what IngeTrazo ships.

### As a stand-alone app

The app runs IngeTrazo's code, so it needs the same Python packages as
IngeTrazo run from source. With a virtual environment in the folder that
holds `batch_converter` (in the Plugin repository, its top folder):

```bash
python3 -m venv .venv
.venv/bin/pip install -r batch_converter/requirements.txt
batch_converter/run.sh
```

`run.sh` uses that `.venv` (or one inside `batch_converter`) when it
exists, `python3` otherwise; `python -m batch_converter` from the folder
that holds `batch_converter` does the same.

The IngeTrazo source folder is found by itself when it is in
`$INGETRAZO_ROOT`, at `../Sources/ingetrazo-<version>` (the newest),
`~/ingetrazo` or `~/ingetrazo-main`; otherwise the app asks for it once
and remembers it. A remembered folder older than 0.6.4 gives way to a
newer checkout found beside it.

## Estimates

- **Space**: before the first file, the sources' size times what that
  format usually becomes (an `.skp` gives about as much `.igz`). Then the
  batch's own output/input ratio takes over gradually. On a real batch of
  219 SketchUp files this kept the estimate within 85–100 % of the final
  size from a quarter of the way on; before that it errs high, which is the
  safe side.
- **Time**: fitted on the files done (a fixed cost per file plus a cost
  per byte). How long a model takes depends on how much geometry it holds
  more than on its file size, so a few heavy models can take most of the
  time, and the estimate cannot see them coming. Read it as a rough guide.

With IngeTrazo 0.6.4.2: the 20 SketchUp files of
`Component/Cuisine` (178 MB) convert in about 9 s, all 20 (IngeTrazo 0.5.9
refused some), giving 18 MB of `.igz` with their pictures; the same in
both modes.

## Permissions

- **Files**: reads the source folder you choose; writes the `.igz` files
  and the log into the destination folder you choose. Writes nothing
  else, except IngeTrazo's own texture cache (what an import from
  IngeTrazo writes too) and its settings (see the table above).
- **Processes**: for DWG, IngeTrazo runs LibreDWG's `dwg2dxf`. The
  stand-alone app also runs its own conversion worker
  (`python -m batch_converter.worker`). The extension starts no process
  of its own.
- **Network**: none.

## How it works

`ui.py` is the window, shared by both modes; it never imports IngeTrazo.
It lists the files (`scan.py`), estimates (`estimate.py`), and hands one
file at a time to a runner:

- the extension (`plugin.py`, from `setup()` in `__init__.py`) gives it
  `engine.InProcessRunner`, which converts in IngeTrazo's process: the
  importers run on the main thread and their progress gives the window a
  turn of the event loop; the `.skp` and `.stl` parses run on a worker
  thread under a local event loop, as IngeTrazo's own import does;
- the stand-alone app (`__main__.py`) uses `runner.Runner`, which sends
  the files to a worker process (`worker.py`) that imports IngeTrazo from
  the checkout.

Both convert with `convert.py`, so a file comes out the same either way.

Internals used (IngeTrazo's 0.x internals may change in a later release):
`formats.skp` (`can_handle`, `parse_skp`, `apply_payload`,
`NeedsConverter`), `formats.dae.load_dae`, `formats.glb.load_glb`,
`formats.obj` (`load_obj`, `suggest_unit`), `formats.stl` (`parse_stl`,
`add_stl_mesh`), `formats.dxf_in` (`open_document`, `suggest_unit_scale`,
`load_dxf`, `NothingToImport`), `formats.dwg_bridge` (`DwgConverter`,
`dwg_to_dxf`, `discard_temp_dxf`, `have_dwg_support`, `DwgBridgeError`),
`formats.igz.save_scene` (with `thumbnail` and `progress`),
`core.scene.Scene`, `core.camera.OrbitCamera` (each file is saved with a
camera that frames the model, so it opens showing it),
`core.purge.iter_meshes`, `core.version`, `core.i18n.current_language`,
`core.extensions.user_plugins_dir`, `core.history.CommandRejected`,
`views.component_thumbs._draw` and `MAX_FACES` (the picture; without
them the files are saved without one), `views.document_thumbnail.png_bytes`.
With cleaning: the Cleaning extension's `command.CleanCommand` and
`Options`, taken from IngeTrazo's loaded `ingetrazo_plugin_cleaning`, or
loaded the way IngeTrazo loads a package plugin. Extension API used:
`setup(app)` and `app.add_menu_action`.

## Tests

From the folder that holds `batch_converter`:

```bash
.venv/bin/python -m pytest -q batch_converter/tests
```

The release zip (`../release/batch_converter-v<version>.zip`, without
`tests/` and the script itself) comes from `batch_converter/make_release.sh`.

The tests make their own source files of every format with IngeTrazo's
exporters, and run the real window headless with both runners (a folder
tree mirrored, files skipped, Cancel, a crashed worker), load the
extension through IngeTrazo's own discovery and in IngeTrazo's real main
window, and check that every text is in every catalog. They are skipped
when no IngeTrazo checkout is found. On a Linux desktop, run them with
`env -u DISPLAY -u WAYLAND_DISPLAY QT_QPA_PLATFORM=offscreen`.

## License

GPL-3.0-or-later; see `LICENSE`.
