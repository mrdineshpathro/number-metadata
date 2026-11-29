"""In-memory batch processing. No temporary files. Numbers are not persisted."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional, TextIO

from phone_metadata.constants import EXIT_INVALID_NUMBER, EXIT_OK, EXIT_USAGE
from phone_metadata.errors import MetadataError, UsageError
from phone_metadata.lookup import inspect_number
from phone_metadata.redact import redact_number
from phone_metadata.schema import SCHEMA_VERSION

__all__ = [
    "DEFAULT_MAX_ENTRIES",
    "DEFAULT_MAX_LINE_LENGTH",
    "BatchReport",
    "process_batch",
    "read_batch_lines",
]

DEFAULT_MAX_LINE_LENGTH = 256
DEFAULT_MAX_ENTRIES = 10000


class BatchLimitError(UsageError):
    error_code = "batch_limit_exceeded"


@dataclass
class BatchLine:
    line_number: int
    ok: bool
    e164: Optional[str] = None
    valid: Optional[bool] = None
    possible: Optional[bool] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    error_reason: Optional[str] = None


@dataclass
class BatchReport:
    lines: list[BatchLine] = field(default_factory=list)
    truncated: bool = False
    limit_message: Optional[str] = None
    stopped_after_limit: bool = False

    def exit_code(self, *, check: bool) -> int:
        if self.truncated:
            return EXIT_USAGE
        if check:
            for item in self.lines:
                if not item.ok or item.valid is False:
                    return EXIT_INVALID_NUMBER
        return EXIT_OK

    def duplicate_groups(self) -> list[dict[str, Any]]:
        groups: dict[str, list[int]] = {}
        for item in self.lines:
            if item.ok and item.e164:
                groups.setdefault(item.e164, []).append(item.line_number)
        return [
            {"e164": key, "lines": nums}
            for key, nums in groups.items()
            if len(nums) > 1
        ]

    def to_json_dict(self, *, redact: bool, find_duplicates: bool) -> dict[str, Any]:
        results = []
        for item in self.lines:
            if item.ok:
                e164 = item.e164 or ""
                if redact:
                    e164 = redact_number(e164)
                results.append(
                    {
                        "line": item.line_number,
                        "ok": True,
                        "e164": e164,
                        "valid": item.valid,
                        "possible": item.possible,
                    }
                )
            else:
                results.append(
                    {
                        "line": item.line_number,
                        "ok": False,
                        "error": {
                            "code": item.error_code,
                            "message": item.error_message,
                            "reason": item.error_reason,
                        },
                    }
                )
        payload: dict[str, Any] = {
            "schema_version": SCHEMA_VERSION,
            "ok": not self.truncated,
            "live_lookup": False,
            "identifies_person": False,
            "batch": True,
            "results": results,
            "limits": {
                "truncated": self.truncated,
                "stopped_after_over_limit_entry": self.stopped_after_limit,
                "over_length_lines_continue": True,
            },
        }
        if find_duplicates:
            dupes = []
            for group in self.duplicate_groups():
                shown = group["e164"]
                if redact:
                    shown = redact_number(str(shown))
                dupes.append({"e164": shown, "lines": group["lines"]})
            payload["duplicates"] = dupes
        if self.limit_message:
            payload["limit_message"] = self.limit_message
        return payload


def read_batch_lines(
    stdin: TextIO,
    *,
    max_line_length: int,
    max_entries: int,
) -> tuple[list[tuple[int, Optional[str]]], Optional[str], bool]:
    """Read stdin line-by-line in memory.

    Over-length lines are returned as ``(line_no, None)`` and reading continues.
    When ``max_entries`` is exceeded, reading stops (further stdin is not consumed
    beyond the current line) and ``stopped`` is True.
    """
    rows: list[tuple[int, Optional[str]]] = []
    line_no = 0
    entries = 0
    stopped = False
    limit_message: Optional[str] = None
    saw_overflow = False

    while True:
        value, overflow, eof = _read_one_line(stdin, max_line_length)
        if eof and value == "" and not overflow:
            break
        line_no += 1
        if not overflow and not value.strip():
            if eof:
                break
            continue
        entries += 1
        if entries > max_entries:
            limit_message = (
                f"Batch exceeds --max-batch-entries ({max_entries}). "
                "Processing stopped; further stdin was not read. "
                "No temporary files were created."
            )
            stopped = True
            break
        if overflow:
            rows.append((line_no, None))
            saw_overflow = True
        else:
            rows.append((line_no, value))
        if eof:
            break

    if saw_overflow and limit_message is None:
        limit_message = (
            f"At least one batch line exceeded --max-line-length ({max_line_length}). "
            "Those lines were skipped and processing continued. "
            "No temporary files were created."
        )
    return rows, limit_message, stopped


def _read_one_line(stdin: TextIO, max_line_length: int) -> tuple[str, bool, bool]:
    chars: list[str] = []
    overflow = False
    while True:
        chunk = stdin.read(1)
        if not chunk:
            return ("" if overflow else "".join(chars), overflow, True)
        if chunk == "\n":
            return ("" if overflow else "".join(chars), overflow, False)
        if chunk == "\r":
            continue
        if overflow:
            continue
        if len(chars) >= max_line_length:
            overflow = True
            chars.clear()
            continue
        chars.append(chunk)


def process_batch(
    rows: list[tuple[int, Optional[str]]],
    *,
    region: Optional[str],
    strict_e164: bool,
    max_line_length: int,
    truncated: bool,
    limit_message: Optional[str],
    stopped: bool,
) -> BatchReport:
    report = BatchReport(
        truncated=truncated,
        limit_message=limit_message,
        stopped_after_limit=stopped,
    )
    for line_no, value in rows:
        if value is None:
            report.lines.append(
                BatchLine(
                    line_number=line_no,
                    ok=False,
                    error_code="line_too_long",
                    error_message=(
                        f"Line {line_no} exceeds max line length "
                        f"({max_line_length}). That entry was skipped; "
                        "later lines were still processed."
                    ),
                    error_reason="line_too_long",
                )
            )
            continue
        try:
            result = inspect_number(value, region, strict_e164=strict_e164)
            report.lines.append(
                BatchLine(
                    line_number=line_no,
                    ok=True,
                    e164=result.e164,
                    valid=result.valid,
                    possible=result.possible,
                )
            )
        except MetadataError as exc:
            report.lines.append(
                BatchLine(
                    line_number=line_no,
                    ok=False,
                    error_code=exc.error_code,
                    error_message=exc.message,
                    error_reason=getattr(exc, "reason", None),
                )
            )
    return report
