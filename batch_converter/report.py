# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The batch's outcome and its log file (plain text, in English: it is
meant to be sent to someone). Plain Python, no Qt."""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from pathlib import Path

from .estimate import format_bytes


@dataclass
class Outcome:
    started: _dt.datetime = field(default_factory=_dt.datetime.now)
    converted: list = field(default_factory=list)     # (job, result)
    failed: list = field(default_factory=list)        # (job, result)
    empty: list = field(default_factory=list)         # (job, result)
    existing: list = field(default_factory=list)      # jobs
    cancelled: bool = False

    def add(self, job, result: dict) -> None:
        if result.get("ok"):
            self.converted.append((job, result))
        elif result.get("kind") == "no_geometry":
            self.empty.append((job, result))
        else:
            self.failed.append((job, result))

    @property
    def written_bytes(self) -> int:
        return sum(int(r.get("out_bytes", 0)) for _j, r in self.converted)


def log_name(when: _dt.datetime) -> str:
    return when.strftime("batch-conversion-%Y-%m-%d_%H-%M-%S.log")


def _size(n) -> str:
    value, unit = format_bytes(n)
    return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"


def render(outcome: Outcome, settings: dict, source_root, dest_root,
           worker_stderr: str = "") -> str:
    """The log file's text."""
    src_root, dst_root = Path(source_root), Path(dest_root)

    def rel(p, root):
        try:
            return str(Path(p).relative_to(root))
        except ValueError:
            return str(p)

    lines = [f"{settings.get('app', 'Batch Converter')} — batch conversion",
             f"Started:      {outcome.started:%Y-%m-%d %H:%M:%S}",
             f"Finished:     {_dt.datetime.now():%Y-%m-%d %H:%M:%S}"
             + ("  (cancelled)" if outcome.cancelled else ""),
             f"IngeTrazo:    {settings.get('ingetrazo', '?')}",
             f"Source:       {src_root}",
             f"Destination:  {dst_root}",
             f"Format:       {settings.get('format', '?')}"
             + (f", unit {settings['unit']}" if settings.get("unit") else "")
             + (f", simplification {settings['simplify']}"
                if settings.get("simplify") else "")
             + (f", faces from outlines {settings['faces']}"
                if settings.get("faces") else ""),
             f"Sub-folders:  {'yes' if settings.get('recursive') else 'no'}",
             f"Picture:      {'yes' if settings.get('thumbnail', True) else 'no'}",
             f"Cleaning:     {settings.get('cleaning') or 'no'}",
             "",
             f"Converted:          {len(outcome.converted)}"
             f"  ({_size(outcome.written_bytes)} written)",
             f"Failed:             {len(outcome.failed)}",
             f"No geometry:        {len(outcome.empty)}",
             f"Already converted:  {len(outcome.existing)}", ""]
    if outcome.failed:
        lines.append("FAILED")
        for job, r in outcome.failed:
            lines.append(f"  {rel(job.src, src_root)}: {r.get('error', '?')}")
        lines.append("")
    if outcome.empty:
        lines.append("NO GEOMETRY (nothing written)")
        lines += [f"  {rel(job.src, src_root)}" for job, _r in outcome.empty]
        lines.append("")
    if outcome.converted:
        lines.append("CONVERTED")
        for job, r in outcome.converted:
            extra = f", in {r['unit']}" if r.get("unit") else ""
            if r.get("cleaned"):
                extra += f", cleaned {r['cleaned']}"
            offset = r.get("offset")
            if offset:
                extra += (", moved near the origin (survey coordinates); offset "
                          + ", ".join(f"{float(c):,.0f}" for c in offset) + " m")
            lines.append(f"  {rel(job.src, src_root)} → {rel(job.dst, dst_root)}"
                         f"  ({float(r.get('seconds', 0)):.1f} s,"
                         f" {_size(r.get('out_bytes', 0))}{extra})")
        lines.append("")
    if outcome.existing:
        lines.append("ALREADY CONVERTED (left as they were)")
        lines += [f"  {rel(job.dst, dst_root)}" for job in outcome.existing]
        lines.append("")
    if worker_stderr.strip():
        lines += ["CONVERTER MESSAGES", worker_stderr.rstrip(), ""]
    return "\n".join(lines)


def write(outcome: Outcome, settings: dict, source_root, dest_root,
          worker_stderr: str = "") -> Path:
    """Write the log into the destination folder; returns its path."""
    dest = Path(dest_root)
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / log_name(outcome.started)
    path.write_text(render(outcome, settings, source_root, dest_root,
                           worker_stderr), encoding="utf-8")
    return path
