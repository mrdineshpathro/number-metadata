"""JSON schema versioning. Field names and types stay stable within a version."""

from __future__ import annotations

from typing import Any, Mapping

from phone_metadata.constants import SOURCE_LABEL

__all__ = ["SCHEMA_VERSION", "with_schema"]

# Schema 4 adds provenance, extension, and possible/valid explanations.
# Field names and types from schema 3 remain.
SCHEMA_VERSION = 4


def with_schema(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Return a new dict with ``schema_version`` first if it is missing."""
    if "schema_version" in payload:
        return dict(payload)
    data = dict(payload)
    extra = {key: data.pop(key) for key in list(data)}
    out: dict[str, Any] = {"schema_version": SCHEMA_VERSION}
    if "source" not in extra:
        out["source"] = SOURCE_LABEL
    out.update(extra)
    return out
