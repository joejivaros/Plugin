# Changelog — Batch Converter

All notable changes; newest first. Versions follow Semantic Versioning.

## 0.2.0 — 2026-12-08

For IngeTrazo 0.6.4 (tested 0.6.4.2); 0.5.x is no longer supported.

- **IngeTrazo extension**: the same folder installs as an extension,
  Extensions ▸ Batch Converter… (also in F3). It converts inside
  IngeTrazo, in a window of its own, without touching the open projects;
  its texts follow IngeTrazo's language and its choices are kept in
  IngeTrazo's settings. The stand-alone app works as before.
- OBJ: the unit can be **guessed from each file's size**, as IngeTrazo's
  Import OBJ preselects it; this is the new default.
- STL: **mesh simplification** can be chosen (none, principal planes, all
  coplanar surfaces), as in IngeTrazo's Import STL.
- DXF, DWG: **create faces from closed planar outlines** (off by
  default, as in IngeTrazo). A drawing with nothing importable counts as
  "no geometry" instead of failed.
- Each document gets **a picture of the model**, as IngeTrazo 0.6's Save
  stores one (file managers and My Library show it). Drawn without
  OpenGL; can be turned off.
- DWG goes through IngeTrazo's non-blocking DWG converter.
- The log gives the options, the unit each file was read in and the
  offset of a model moved near the origin (survey coordinates).
- The progress bar also moves within a file when the converter reports.
- The code moved to the Plugin repository (joejivaros/Plugin), beside
  the other extensions; `run.sh`, `requirements.txt` and the tests are
  inside the `batch_converter` folder.
- Stand-alone: finds the newest `../Sources/ingetrazo-*`, and a remembered
  checkout older than 0.6.4 gives way to a newer one.
- The Cleaning extension disabled in the extension manager is not used;
  IngeTrazo's extensions folder is found on Windows too.
- Translations: Spanish and French.
- Requirements in step with IngeTrazo 0.6.4.2 (openskp pin).
- Tested on 20 real SketchUp files (all converted; IngeTrazo 0.5.9 refused
  some) and 7 STL files, in both modes.

## 0.1.0 — 2026-10-22

First release.

- Converts a folder of SKP (SketchUp), DAE (COLLADA), GLB/glTF, OBJ, STL,
  DXF or DWG files into IngeTrazo `.igz` documents with IngeTrazo's own
  importers, optionally including every sub-folder. The destination gets
  the same folder structure.
- OBJ and STL: a unit for the whole batch. DXF and DWG: each drawing's unit
  is measured, the batch's unit is the fallback.
- Files already converted are skipped, so a batch can be run again after a
  Cancel or a failure.
- Progress bar, `done/total` counter, estimated time and the space needed
  at the destination (with the free space), recalculated after each file.
- Cancel stops after the current file. A file that fails, or crashes the
  converter, is reported and the batch goes on. A log is written into the
  destination folder.
- Optional: clean each model with the Cleaning extension before saving.
- Optional: open the destination folder when the batch is done.
- Converted files open framed on the model.
- Tested on 219 SketchUp files (798 MB): 212 converted, 7 refused by
  IngeTrazo's own `.skp` reader (reported with what to do).
