# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Which files to convert, and where each result goes.

The destination mirrors the source: ``<source>/A/B/chair.skp`` becomes
``<destination>/A/B/chair.igz``. A result that already exists is skipped,
so running the batch again after a cancel or an error converts only what
is missing. Plain Python, no Qt.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

DEST_SUFFIX = ".igz"


@dataclass(frozen=True)
class Job:
    src: Path
    dst: Path
    size: int                    # bytes of the source file


@dataclass
class Plan:
    jobs: list[Job] = field(default_factory=list)
    #: Sources whose result is already there (not converted again).
    existing: list[Job] = field(default_factory=list)

    @property
    def input_bytes(self) -> int:
        return sum(j.size for j in self.jobs)


def destination_for(src: Path, source_root: Path, dest_root: Path) -> Path:
    """Where the .igz of ``src`` goes: same relative folder, same stem."""
    rel = src.relative_to(source_root)
    return dest_root / rel.parent / (rel.stem + DEST_SUFFIX)


def find_sources(source_root: Path, extensions, recursive: bool) -> list[Path]:
    """The files under ``source_root`` with one of ``extensions`` (any
    case), sorted; sub-folders only when ``recursive``. Symbolic links to
    folders are not followed (no loops)."""
    exts = {e.lower() for e in extensions}
    found: list[Path] = []
    if recursive:
        for folder, dirs, files in os.walk(source_root, followlinks=False):
            dirs.sort()
            for name in files:
                if os.path.splitext(name)[1].lower() in exts:
                    found.append(Path(folder) / name)
    else:
        for entry in os.scandir(source_root):
            if (entry.is_file()
                    and os.path.splitext(entry.name)[1].lower() in exts):
                found.append(Path(entry.path))
    return sorted(found, key=lambda p: str(p).lower())


def make_plan(source_root, dest_root, extensions, recursive: bool) -> Plan:
    """Every conversion to do, the already-done ones set apart.

    Two sources that would land on the same result (``a.glb`` and
    ``a.gltf`` in one folder) keep the first; the second is reported as
    existing, never silently overwritten."""
    source_root, dest_root = Path(source_root), Path(dest_root)
    plan = Plan()
    taken: set[Path] = set()
    for src in find_sources(source_root, extensions, recursive):
        dst = destination_for(src, source_root, dest_root)
        try:
            size = src.stat().st_size
        except OSError:
            continue
        job = Job(src, dst, size)
        if dst in taken or dst.exists():
            plan.existing.append(job)
        else:
            plan.jobs.append(job)
        taken.add(dst)
    return plan
