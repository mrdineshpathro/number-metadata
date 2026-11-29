"""CLI-facing error types with stable exit codes."""

from __future__ import annotations

from phone_metadata.constants import (
    EXIT_INVALID_NUMBER,
    EXIT_MISSING_REGION,
    EXIT_UNEXPECTED,
    EXIT_UNSUPPORTED_REGION,
    EXIT_USAGE,
)

__all__ = [
    "InvalidNumberError",
    "MetadataError",
    "MissingRegionError",
    "UnexpectedMetadataError",
    "UnsupportedCallingCodeError",
    "UnsupportedRegionError",
    "UsageError",
]


class MetadataError(Exception):
    """Base error for user-visible failures."""

    exit_code = EXIT_UNEXPECTED
    error_code = "error"

    def __init__(self, message: str, reason: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.reason = reason


class InvalidNumberError(MetadataError):
    exit_code = EXIT_INVALID_NUMBER
    error_code = "invalid_number"


class MissingRegionError(MetadataError):
    exit_code = EXIT_MISSING_REGION
    error_code = "missing_region"


class UnsupportedRegionError(MetadataError):
    exit_code = EXIT_UNSUPPORTED_REGION
    error_code = "unsupported_region"


class UnsupportedCallingCodeError(MetadataError):
    exit_code = EXIT_UNSUPPORTED_REGION
    error_code = "unsupported_calling_code"


class UsageError(MetadataError):
    exit_code = EXIT_USAGE
    error_code = "usage"


class UnexpectedMetadataError(MetadataError):
    exit_code = EXIT_UNEXPECTED
    error_code = "unexpected"
