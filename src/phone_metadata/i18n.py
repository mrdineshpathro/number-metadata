"""Offline interface translations from bundled JSON files.

JSON field names and machine-readable values stay in English. This module
never downloads translations.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

__all__ = ["available_languages", "normalize_lang", "translate"]

_LOCALE_DIR = Path(__file__).resolve().parent / "locale"


def available_languages() -> tuple[str, ...]:
    names = sorted(path.stem for path in _LOCALE_DIR.glob("*.json"))
    return tuple(names)


def normalize_lang(value: str | None) -> str:
    if not value:
        return "en"
    raw = value.strip().replace("-", "_")
    if not raw:
        return "en"
    lower = raw.lower()
    if lower in {"c", "posix"}:
        return "en"
    # LANG=es_MX.UTF-8 -> es_MX then es
    primary = lower.split(".")[0]
    return primary


@lru_cache(maxsize=16)
def _load(lang: str) -> dict[str, Any]:
    path = _LOCALE_DIR / f"{lang}.json"
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _catalog(lang: str) -> Mapping[str, Any]:
    code = normalize_lang(lang)
    english = _load("en")
    if code == "en":
        return english
    specific = _load(code)
    if specific:
        merged = dict(english)
        merged.update(specific)
        return merged
    if "_" in code:
        short = code.split("_", 1)[0]
        partial = _load(short)
        if partial:
            merged = dict(english)
            merged.update(partial)
            return merged
    return english


def translate(key: str, lang: str | None = "en", **kwargs: object) -> str:
    catalog = _catalog(lang or "en")
    template = catalog.get(key)
    if not isinstance(template, str):
        fallback = _load("en").get(key, key)
        template = fallback if isinstance(fallback, str) else key
    if kwargs:
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError, ValueError):
            return template
    return template
