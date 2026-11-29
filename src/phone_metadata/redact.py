"""Redact subscriber digits in displayed numbers. Never writes files."""

from __future__ import annotations

__all__ = ["redact_number"]

KEEP_LAST = 2

# Digit runs long enough to be a subscriber number in an error string.
_MIN_REDACT_DIGITS = 6


def redact_number(value: str, keep_last: int = KEEP_LAST) -> str:
    """Mask digits in a formatted number, keeping the last ``keep_last`` digits.

    Non-digit characters are preserved. This is for display only so output can
    be shared without reprinting the submitted subscriber number.
    """
    if not value:
        return value
    digit_count = sum(1 for char in value if char.isdigit())
    if digit_count == 0:
        return value
    keep = max(0, keep_last)
    redact_count = max(0, digit_count - keep)
    seen = 0
    chars: list[str] = []
    for char in value:
        if char.isdigit():
            if seen < redact_count:
                chars.append("X")
            else:
                chars.append(char)
            seen += 1
        else:
            chars.append(char)
    return "".join(chars)


def contains_full_number(haystack: str, number: str) -> bool:
    """True if the unredacted digit sequence of ``number`` appears in ``haystack``."""
    digits = "".join(ch for ch in number if ch.isdigit())
    if len(digits) < _MIN_REDACT_DIGITS:
        return False
    return digits in "".join(ch for ch in haystack if ch.isdigit())


def redact_message(text: str, keep_last: int = KEEP_LAST) -> str:
    """Mask digit runs in free text (errors, batch lines) when --redact is on."""
    if not text:
        return text
    if sum(1 for ch in text if ch.isdigit()) < _MIN_REDACT_DIGITS:
        return text
    return redact_number(text, keep_last=keep_last)
