"""Selectable output fields. Names are stable machine identifiers."""

from __future__ import annotations

from typing import Iterable, Optional, Sequence

from phone_metadata.errors import UsageError

__all__ = [
    "ALIASES",
    "AVAILABLE_FIELDS",
    "DEFAULT_CSV_FIELDS",
    "parse_fields",
]

AVAILABLE_FIELDS: tuple[str, ...] = (
    "e164",
    "international",
    "national",
    "country_code",
    "region",
    "possible",
    "valid",
    "type",
    "time_zones",
    "description",
    "carrier",
    "provided_as",
    "non_geographic",
    "possible_reason",
    "extension",
)

ALIASES = {
    "number_type": "type",
    "geo": "description",
    "geography": "description",
    "timezone": "time_zones",
    "timezones": "time_zones",
    "calling_code": "country_code",
}

DEFAULT_CSV_FIELDS: tuple[str, ...] = AVAILABLE_FIELDS


def parse_fields(raw: Optional[str], allowed: Optional[Iterable[str]] = None) -> Optional[list[str]]:
    """Parse a comma-separated --fields value. ``None`` means all default fields."""
    if raw is None:
        return None
    allowed_set = set(allowed) if allowed is not None else set(AVAILABLE_FIELDS)
    parts = [item.strip() for item in raw.split(",")]
    parts = [item for item in parts if item]
    if not parts:
        raise UsageError(
            "The --fields value is empty. Provide one or more field names, "
            f"for example: --fields type,region,valid. Available: {_join(sorted(allowed_set))}."
        )
    resolved: list[str] = []
    unknown: list[str] = []
    for part in parts:
        name = ALIASES.get(part, part)
        if name not in allowed_set:
            unknown.append(part)
        elif name not in resolved:
            resolved.append(name)
    if unknown:
        raise UsageError(
            "Unknown field name(s): "
            + ", ".join(unknown)
            + f". Available fields: {_join(sorted(allowed_set))}."
        )
    return resolved


def _join(names: Sequence[str]) -> str:
    return ", ".join(names)
