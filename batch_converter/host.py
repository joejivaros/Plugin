# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""Finding IngeTrazo and the Cleaning extension. Nothing here imports
IngeTrazo.

The stand-alone app uses the importers of an IngeTrazo source checkout,
looked for in order: ``$INGETRAZO_ROOT``, the folder chosen last time
(passed in by the window), the newest ``../Sources/ingetrazo-*`` beside
this app, and ``~/ingetrazo`` / ``~/ingetrazo-main``. A folder counts when
it has ``core/version.py`` and ``formats/igz.py``.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

#: The folder holding the ``batch_converter`` package (the Plugin
#: repository, beside ``../Sources``).
APP_DIR = Path(__file__).resolve().parent.parent
#: The oldest IngeTrazo this version was written for.
MIN_VERSION = (0, 6, 4)

_VERSION = re.compile(r'__version__\s*=\s*"([^"]+)"')


def is_checkout(folder) -> bool:
    if not folder:
        return False
    root = Path(folder)
    return (root / "core" / "version.py").is_file() and \
        (root / "formats" / "igz.py").is_file()


def version_of(folder) -> str | None:
    """IngeTrazo's version string, read from the file (not imported)."""
    try:
        text = (Path(folder) / "core" / "version.py").read_text(encoding="utf-8")
    except OSError:
        return None
    m = _VERSION.search(text)
    return m.group(1) if m else None


def version_tuple(text: str | None) -> tuple[int, ...]:
    """``"0.6.4.2"`` → ``(0, 6, 4, 2)``; unreadable parts count as 0, and
    an unknown version is ``()`` (older than any)."""
    if not text:
        return ()
    out = []
    for part in text.split("."):
        digits = re.match(r"\d+", part)
        out.append(int(digits.group()) if digits else 0)
    return tuple(out)


def _sources_checkouts() -> list[Path]:
    """``../Sources/ingetrazo-*`` beside this app, newest version first."""
    sources = APP_DIR.parent / "Sources"
    try:
        found = [p for p in sources.glob("ingetrazo-*") if is_checkout(p)]
    except OSError:
        return []
    return sorted(found, key=lambda p: version_tuple(version_of(p)), reverse=True)


def candidates(saved: str | None = None) -> list[Path]:
    out = []
    for c in (os.environ.get("INGETRAZO_ROOT"), saved, *_sources_checkouts(),
              Path.home() / "ingetrazo", Path.home() / "ingetrazo-main"):
        if c:
            out.append(Path(c).expanduser())
    return out


def find_checkout(saved: str | None = None) -> Path | None:
    """The IngeTrazo checkout to use, or ``None``.

    ``$INGETRAZO_ROOT`` is used as it is. Otherwise the first candidate at
    least :data:`MIN_VERSION` wins, so a folder remembered from an older
    IngeTrazo gives way to a newer checkout found beside it; when none is
    recent enough, the first one found."""
    env = os.environ.get("INGETRAZO_ROOT")
    if env and is_checkout(Path(env).expanduser()):
        return Path(env).expanduser().resolve()
    found = [c for c in candidates(saved) if is_checkout(c)]
    for c in found:
        if version_tuple(version_of(c)) >= MIN_VERSION:
            return c.resolve()
    return found[0].resolve() if found else None


def user_plugins_dir() -> Path:
    """IngeTrazo's per-user extensions folder (``core.extensions``)."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA")
                    or (Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME")
                    or (Path.home() / ".local" / "share"))
    return base / "ingetrazo" / "plugins"


def cleaning_plugin_dirs(root: Path | None) -> list[Path]:
    """Where the Cleaning extension may be installed: IngeTrazo's per-user
    extensions folder, the checkout's bundled plugins, and the folder holding
    this app (the Plugin repository keeps Cleaning beside it)."""
    out = [user_plugins_dir(), APP_DIR]
    if root is not None:
        out.insert(1, Path(root) / "plugins")
    return out


def find_cleaning(root: Path | None) -> Path | None:
    """The folder holding the ``cleaning`` extension package, or ``None``.
    One the extension manager disabled (a ``.disabled`` file) is left out."""
    for folder in cleaning_plugin_dirs(root):
        pkg = folder / "cleaning"
        if (pkg / "__init__.py").is_file() and not (pkg / ".disabled").exists():
            return folder
    return None
