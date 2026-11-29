"""Detect unsafe/invisible input and make values safe to print.

Parsing never silently strips these characters to change a number.
Display sanitization is defense in depth and does not feed the parser.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Iterable, Optional

from phone_metadata.errors import InvalidNumberError

__all__ = [
    "classify_invisible",
    "has_unsafe_controls",
    "is_strict_e164",
    "normalize_unicode_digits",
    "prepare_number_text",
    "sanitize_for_display",
    "display_digits",
]

# Bidirectional overrides and isolates.
_BIDI = frozenset(
    {
        "\u061c",
        "\u200e",
        "\u200f",
        "\u202a",
        "\u202b",
        "\u202c",
        "\u202d",
        "\u202e",
        "\u2066",
        "\u2067",
        "\u2068",
        "\u2069",
    }
)
_ZERO_WIDTH = frozenset(
    {
        "\u00ad",
        "\u034f",
        "\u180e",
        "\u200b",
        "\u200c",
        "\u200d",
        "\u2060",
        "\u2061",
        "\u2062",
        "\u2063",
        "\u2064",
        "\ufeff",
        "\uffa0",
    }
)

# Phone punctuation commonly used in national/international formatting.
_PHONE_PUNCT = frozenset("+.()/- ")

_STRICT_E164 = re.compile(r"^\+[1-9]\d{1,14}$")
_ANSI_OR_OSC = re.compile(r"(?:\x1b[@-Z\\-_]|\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x9b[0-?]*[ -/]*[@-~])")


def is_strict_e164(text: str) -> bool:
    """True when ``text`` is + followed only by 2–15 digits, first digit 1–9."""
    return bool(_STRICT_E164.fullmatch(text))


def classify_invisible(text: str) -> list[str]:
    """Return category labels for suspicious invisible characters.

    Unicode decimal digits (Nd) are not treated as invisible.
    """
    found: list[str] = []
    seen: set[str] = set()

    def add(label: str) -> None:
        if label not in seen:
            seen.add(label)
            found.append(label)

    for char in text:
        if char in _BIDI:
            add("bidi_control")
            continue
        if char in _ZERO_WIDTH:
            add("zero_width")
            continue
        category = unicodedata.category(char)
        if category == "Cf" and char not in "\u00ad":
            add("format_control")
        elif category == "Cc" and char not in "\t":
            add("control")
        elif category == "Cs":
            add("surrogate")
    return found


def has_unsafe_controls(text: str) -> bool:
    if "\x1b" in text or "\x9b" in text or "\x9d" in text:
        return True
    if "\r" in text or "\n" in text or "\x00" in text:
        return True
    for char in text:
        category = unicodedata.category(char)
        if category == "Cc" and char not in "\t":
            return True
        if ord(char) < 32 and char not in "\t":
            return True
        if 0x7F <= ord(char) <= 0x9F:
            return True
    return False


def normalize_unicode_digits(text: str) -> tuple[str, bool]:
    """Map Unicode decimal digits (Nd) to ASCII 0–9. Other characters unchanged."""
    chars: list[str] = []
    changed = False
    for char in text:
        if char.isdecimal() and char not in "0123456789":
            chars.append(str(unicodedata.digit(char)))
            changed = True
        else:
            chars.append(char)
    return "".join(chars), changed


def prepare_number_text(raw: str, *, strict_e164: bool = False) -> tuple[str, bool]:
    """Validate safety and return (parse_text, unicode_digits_normalized).

    Does not strip invisible or control characters; those are errors.
    """
    if raw is None:
        raise InvalidNumberError("No phone number was provided.", reason="empty")
    text = raw.strip()
    if not text:
        raise InvalidNumberError("No phone number was provided.", reason="empty")

    invisible = classify_invisible(text)
    if invisible:
        raise InvalidNumberError(
            "Input contains invisible or bidirectional characters ("
            + ", ".join(invisible)
            + "). The value was not modified or parsed. Remove them and retry.",
            reason="invisible_characters",
        )
    if has_unsafe_controls(text):
        raise InvalidNumberError(
            "Input contains terminal or control characters. The value was not "
            "modified or parsed. Remove them and retry.",
            reason="unsafe_control_characters",
        )

    normalized, digits_changed = normalize_unicode_digits(text)
    if not any(char.isdigit() for char in normalized):
        raise InvalidNumberError(
            "The input could not be parsed as a phone number using local "
            "numbering-plan metadata: no digits were found.",
            reason="not_a_number",
        )
    if strict_e164 and not is_strict_e164(normalized):
        raise InvalidNumberError(
            "Strict E.164 input must be a single token: '+' followed only by "
            "digits (no spaces or punctuation), 2 to 15 digits total, first "
            "digit 1-9. E.164 syntax alone does not prove assignment or activity.",
            reason="not_strict_e164",
        )
    return normalized, digits_changed


_DEVANAGARI_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")


def display_digits(value: str, mode: str = "ascii") -> str:
    """Display-only digit mapping. Never used for parsing, comparison, or E.164."""
    if mode != "native" or not value:
        return value
    return value.translate(_DEVANAGARI_DIGITS)


def sanitize_for_display(value: Optional[str]) -> str:
    """Make a string safe to print: one line, no CSI/OSC, no extra C0 controls."""
    if value is None:
        return ""
    text = _ANSI_OR_OSC.sub("", value)
    text = text.replace("\r", "").replace("\n", " ").replace("\x00", "")
    cleaned: list[str] = []
    for char in text:
        category = unicodedata.category(char)
        if category in {"Cc", "Cf", "Cs"}:
            continue
        if ord(char) < 32 or ord(char) == 127:
            continue
        cleaned.append(char)
    return "".join(cleaned)


def reasons_as_text(labels: Iterable[str]) -> str:
    return ", ".join(labels)
