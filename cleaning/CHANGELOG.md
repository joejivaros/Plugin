# Changelog — Cleaning

All notable changes; newest first. Versions follow Semantic Versioning.

## 0.1.3 — 2026-12-05

- Faster: **Merge coplanar faces** now merges each flat region in one go
  instead of two faces at a time. A cushion model of 18,000 facets
  (`pillow.skp`) went from about 7 minutes to 1.5 s; a 3,600-square floor
  takes a third of a second. Each region grows from one face and takes a
  neighbour only within the angle tolerance of that face's plane. Results
  on real models are the same (the house test model: 159 merges instead
  of 160), and every merged face stays flat within the tolerance.
  Fixes IngeTrazo seeming to freeze when this option is on: on a
  210,000-face studio model, Analyse and Clean now take about 8 s each
  (versions 0.1.0 to 0.1.2 had not finished after several minutes).
- Fixed: with several projects open in tabs (IngeTrazo 0.6), the open
  Cleaning window kept working on the project it was opened in. It now
  follows the tab in front.
- Tested with IngeTrazo 0.6.4.2.

## 0.1.2 — 2026-10-21

- Fixed: the toolbar icon's theme watcher was installed on the whole
  application and redrew the icon on every widget's palette change. With
  extensions that restyle widgets on each mouse event, this slowed
  IngeTrazo down a lot (reported for Divide Points, which shares the code).
  It now watches only its own toolbar, and redraws only when the ink or
  accent colour really changed.

## 0.1.1 — 2026-10-21

- Fixed: after cleaning some models, saving failed with "list index out of
  range" and the model could not be saved. A hole listing only two points
  twice (`a, a, b, b`, left by an import) became a two-point hole once its
  repeated corners were repaired, and IngeTrazo cannot save a hole of fewer
  than three points. **Repair degenerate faces** now removes holes that
  have no area. Seen on a 175,000-face house model.
- Added: a safety check. If a clean-up would ever leave a face with fewer
  than three corners, it is rolled back whole and the dialog says it
  failed, instead of leaving a model that cannot be saved.

## 0.1.0 — 2026-10-21

First release.

- **Extensions ▸ Cleaning ▸ Clean Up…** opens a dialog where you tick what
  to clean:
  - Geometry: repair degenerate faces (erase faces with no area, repair
    faces that list a corner twice, erase zero-length edges), erase
    duplicate faces, merge coplanar faces (angle tolerance, optionally only
    faces with the same material), erase stray edges, repair split edges.
    Loose vertices are always removed.
  - Model: merge identical materials, purge unused materials, purge unused
    layers, erase empty groups.
- Apply to the whole model, only what is being edited, or only the
  selection. Locked groups are never touched.
- **Analyse** counts what would be cleaned without changing the model;
  **Clean** does it as one undo step.
- **Show in toolbar** (in the menu and in the dialog) adds a toolbar with a
  broom button. The icon is drawn in code and follows the accent colour
  chosen in Preferences.
- English, Spanish and French.
