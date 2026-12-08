# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 G. Andreotti
"""The converter's UI translations: ``i18n/<lang>.json`` next to this file.

Same format as IngeTrazo's ``i18n/es.json`` — a flat map from the English
source text to its translation. Inside IngeTrazo the language is
IngeTrazo's current one; the stand-alone app follows the system's. A
missing file or key falls back to the English text.
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

log = logging.getLogger("ingetrazo.plugins")

_DIR = Path(__file__).parent / "i18n"
_catalogs: dict[str, dict[str, str]] = {}


def _host_language() -> str | None:
    """IngeTrazo's language when running inside it, else ``None``. Only
    asked when IngeTrazo's ``core.i18n`` is already loaded: the stand-alone
    window never imports IngeTrazo."""
    i18n = sys.modules.get("core.i18n")
    current = getattr(i18n, "current_language", None)
    if current is None:
        return None
    try:
        return current() or "en"
    except Exception:  # noqa: BLE001 — fall back to the system's language
        return None


def _system_language() -> str:
    """The system's UI language (``"fr"``, ``"pt-BR"``…)."""
    from PySide6.QtCore import QLocale
    # The default locale is the system's (nothing in the app changes it).
    name = QLocale().name()                        # "fr_FR", "pt_BR"
    for lang in (name.replace("_", "-"), name.split("_")[0]):
        if (_DIR / f"{lang}.json").is_file():
            return lang
    return "en"


def language() -> str:
    """The language the texts are shown in; English when no catalog
    exists for it."""
    lang = _host_language() or _system_language()
    return lang if (_DIR / f"{lang}.json").is_file() else "en"


def catalog(lang: str) -> dict[str, str]:
    """The ``{english: translation}`` map for ``lang`` (cached)."""
    if lang not in _catalogs:
        path = _DIR / f"{lang}.json"
        data: dict[str, str] = {}
        if path.is_file():
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    data = {str(k): str(v) for k, v in raw.items()}
            except (OSError, ValueError):
                log.warning("batch_converter: cannot read %s", path)
        _catalogs[lang] = data
    return _catalogs[lang]


def t(text: str, /, **kwargs) -> str:
    """``text`` in the current language, with ``kwargs`` interpolated."""
    out = catalog(language()).get(text) or text
    if kwargs:
        try:
            return out.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return text.format(**kwargs)
    return out
