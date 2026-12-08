# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The stand-alone app's conversion worker: a child process that imports
IngeTrazo from a source checkout and converts the files the window sends
it, one at a time. (Inside IngeTrazo, :mod:`.engine` converts instead.)

Running apart from the window keeps the window responsive (a big .skp
parses for seconds of pure Python), gives back the memory of each model,
and survives a file that crashes the importer: the window marks that file
failed and starts a new worker.

Protocol: one JSON object per line on stdin, one answer per line on
stdout. Anything IngeTrazo prints goes to stderr instead.

- ``{"op": "hello"}`` → ``{"op": "hello", "ingetrazo": "0.6.4.2",
  "formats": {"skp": null, "dwg": "<why not>", ...}, "cleaning": "0.1.3"}``
- ``{"op": "convert", "id": 3, "src": ..., "dst": ..., "format": "skp",
  "unit": "m", "simplify": "principal", "faces": false, "thumbnail": true,
  "clean": "<folder>" | null}`` → ``{"op": "result", "id": 3, "ok": true,
  ...}`` or ``{... "ok": false, "kind": "no_geometry" | "error", "error":
  "<message>"}``
- ``{"op": "quit"}`` ends the process.

Run as ``python -m batch_converter.worker --ingetrazo <checkout>``.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def _open_protocol():
    """A private copy of stdout for the answers; ``print`` goes to stderr."""
    out = os.fdopen(os.dup(sys.stdout.fileno()), "w", encoding="utf-8",
                    buffering=1)
    sys.stdout = sys.stderr
    return out


def _report_error(src, text: str) -> None:
    print(f"--- {src}\n{text}", file=sys.stderr)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="batch_converter.worker")
    parser.add_argument("--ingetrazo", required=True,
                        help="IngeTrazo source checkout")
    parser.add_argument("--cleaning", default=None,
                        help="folder holding the Cleaning extension")
    args = parser.parse_args(argv)
    proto = _open_protocol()
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    root = str(Path(args.ingetrazo).resolve())
    if root not in sys.path:
        sys.path.insert(0, root)
    from PySide6.QtWidgets import QApplication
    _app = QApplication.instance() or QApplication(["batch_converter.worker"])
    from .convert import attempt, host_info
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        op = msg.get("op") if isinstance(msg, dict) else None
        if op == "quit":
            break
        if op == "hello":
            answer = {"op": "hello", **host_info(args.cleaning)}
        elif op == "convert":
            answer = {"op": "result", "id": msg.get("id"),
                      **attempt(msg.get("src"), msg.get("dst"), msg,
                                on_error=_report_error)}
        else:
            continue
        proto.write(json.dumps(answer) + "\n")
        proto.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
