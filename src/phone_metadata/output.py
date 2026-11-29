"""Stdout formatters (text, JSON, CSV). Never write result files."""

from __future__ import annotations

import csv
import json
from io import StringIO
from typing import Any, Iterable, Optional, Sequence, TextIO

from phone_metadata.redact import redact_number
from phone_metadata.schema import with_schema

__all__ = ["csv_rows", "dump_csv", "dump_json", "dump_jsonl", "json_dumps", "redact_fields"]


def dump_json(payload: Any, out: TextIO) -> None:
    if isinstance(payload, dict):
        payload = with_schema(payload)
    json.dump(payload, out, indent=2, sort_keys=False, ensure_ascii=False)
    out.write("\n")


def dump_jsonl(payload: Any, out: TextIO) -> None:
    if isinstance(payload, dict):
        payload = with_schema(payload)
    json.dump(payload, out, ensure_ascii=False, separators=(",", ":"))
    out.write("\n")


def json_dumps(payload: Any) -> str:
    return json.dumps(payload, indent=2, sort_keys=False, ensure_ascii=False) + "\n"


def dump_csv(
    rows: Sequence[dict[str, Any]],
    fieldnames: Sequence[str],
    out: TextIO,
) -> None:
    writer = csv.DictWriter(
        out,
        fieldnames=list(fieldnames),
        extrasaction="ignore",
        lineterminator="\n",
        quoting=csv.QUOTE_MINIMAL,
    )
    writer.writeheader()
    for row in rows:
        writer.writerow({name: _csv_cell(row.get(name)) for name in fieldnames})


def csv_rows(
    rows: Iterable[dict[str, Any]],
    fieldnames: Sequence[str],
) -> str:
    buffer = StringIO()
    dump_csv(list(rows), fieldnames, buffer)
    return buffer.getvalue()


def redact_fields(values: dict[str, Any], names: Iterable[str]) -> dict[str, Any]:
    redacted = dict(values)
    for name in names:
        current = redacted.get(name)
        if isinstance(current, str):
            redacted[name] = redact_number(current)
    return redacted


def _csv_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (list, tuple)):
        return ";".join(_csv_cell(item) for item in value)
    return str(value)
