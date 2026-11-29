"""Non-sensitive preference loading.

Never put phone numbers in configuration. This module never creates a config
file and never writes submitted numbers.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from phone_metadata.errors import UsageError

__all__ = ["Preferences", "config_path", "load_preferences"]

ALLOWED_KEYS = frozenset(
    {
        "region",
        "format",
        "color",
        "banner",
        "lang",
        "redact",
        "plain",
        "max_line_length",
        "max_batch_entries",
    }
)
NUMERIC_KEYS = frozenset({"max_line_length", "max_batch_entries"})
FORBIDDEN_KEYS = frozenset(
    {
        "number",
        "phone",
        "phonenumber",
        "phone_number",
        "e164",
        "national",
        "international",
        "msisdn",
    }
)
ALLOWED_FORMATS = frozenset({"text", "json", "jsonl", "csv", "markdown"})
ALLOWED_COLORS = frozenset({"auto", "always", "never"})

ENV_NO_CONFIG = "PHONE_METADATA_NO_CONFIG"
ENV_CONFIG = "PHONE_METADATA_CONFIG"
ENV_REGION = "PHONE_METADATA_REGION"
ENV_FORMAT = "PHONE_METADATA_FORMAT"
ENV_COLOR = "PHONE_METADATA_COLOR"
ENV_BANNER = "PHONE_METADATA_BANNER"
ENV_LANG = "PHONE_METADATA_LANG"
ENV_REDACT = "PHONE_METADATA_REDACT"
ENV_PLAIN = "PHONE_METADATA_PLAIN"
ENV_MAX_LINE = "PHONE_METADATA_MAX_LINE_LENGTH"
ENV_MAX_BATCH = "PHONE_METADATA_MAX_BATCH_ENTRIES"


@dataclass(frozen=True)
class Preferences:
    region: Optional[str] = None
    format: Optional[str] = None
    color: str = "auto"
    banner: bool = True
    lang: Optional[str] = None
    redact: bool = False
    plain: bool = False
    max_line_length: Optional[int] = None
    max_batch_entries: Optional[int] = None
    config_path: Optional[Path] = None
    config_disabled: bool = False


def config_path() -> Path:
    """Default documented location (never created automatically)."""
    override = os.environ.get(ENV_CONFIG, "").strip()
    if override:
        return Path(override).expanduser()
    xdg = os.environ.get("XDG_CONFIG_HOME", "").strip()
    if xdg:
        return Path(xdg).expanduser() / "phone-metadata" / "config.toml"
    return Path.home() / ".config" / "phone-metadata" / "config.toml"


def load_preferences(*, disabled: bool = False) -> Preferences:
    if disabled or _env_truthy(os.environ.get(ENV_NO_CONFIG)):
        prefs = _from_env(Preferences(config_disabled=True))
        return prefs

    path = config_path()
    values: dict[str, str] = {}
    used_path: Optional[Path] = None
    if path.is_file():
        used_path = path
        values.update(_parse_file(path))
    prefs = Preferences(
        region=_clean_region(values.get("region")),
        format=_clean_format(values.get("format")),
        color=_clean_color(values.get("color")) or "auto",
        banner=_clean_bool(values.get("banner"), default=True),
        lang=_clean_lang(values.get("lang")),
        redact=_clean_bool(values.get("redact"), default=False),
        plain=_clean_bool(values.get("plain"), default=False),
        max_line_length=_clean_int(values.get("max_line_length")),
        max_batch_entries=_clean_int(values.get("max_batch_entries")),
        config_path=used_path,
        config_disabled=False,
    )
    return _from_env(prefs)


def _from_env(prefs: Preferences) -> Preferences:
    region = os.environ.get(ENV_REGION, "").strip() or prefs.region
    fmt = os.environ.get(ENV_FORMAT, "").strip() or prefs.format
    color = os.environ.get(ENV_COLOR, "").strip() or prefs.color
    lang = os.environ.get(ENV_LANG, "").strip() or prefs.lang
    banner = prefs.banner
    if ENV_BANNER in os.environ:
        banner = _env_truthy(os.environ.get(ENV_BANNER))
    redact = prefs.redact
    if ENV_REDACT in os.environ:
        redact = _env_truthy(os.environ.get(ENV_REDACT))
    plain = prefs.plain
    if ENV_PLAIN in os.environ:
        plain = _env_truthy(os.environ.get(ENV_PLAIN))
    max_line = prefs.max_line_length
    if os.environ.get(ENV_MAX_LINE, "").strip():
        max_line = _clean_int(os.environ.get(ENV_MAX_LINE))
    max_batch = prefs.max_batch_entries
    if os.environ.get(ENV_MAX_BATCH, "").strip():
        max_batch = _clean_int(os.environ.get(ENV_MAX_BATCH))
    return Preferences(
        region=_clean_region(region),
        format=_clean_format(fmt) if fmt else prefs.format,
        color=_clean_color(color) or "auto",
        banner=banner,
        lang=_clean_lang(lang),
        redact=redact,
        plain=plain,
        max_line_length=max_line,
        max_batch_entries=max_batch,
        config_path=prefs.config_path,
        config_disabled=prefs.config_disabled,
    )


def _parse_file(path: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8")
    values: dict[str, str] = {}
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("["):
            continue
        if "=" not in line:
            raise UsageError(
                f"Invalid config at {path}:{line_no}. Use key = value. "
                "Never put phone numbers in this file."
            )
        key, _, rest = line.partition("=")
        key = key.strip().lower()
        value = rest.strip().strip("'").strip('"')
        if key in FORBIDDEN_KEYS or _looks_like_phone_key(key):
            raise UsageError(
                f"Config key {key!r} is not allowed. Never put phone numbers "
                f"in configuration ({path})."
            )
        if key not in ALLOWED_KEYS:
            raise UsageError(
                f"Unknown config key {key!r} in {path}. Allowed: "
                + ", ".join(sorted(ALLOWED_KEYS))
                + ". Never put phone numbers in this file."
            )
        if key not in NUMERIC_KEYS and _looks_like_phone_value(value):
            raise UsageError(
                f"Config value for {key!r} looks like a phone number. "
                f"Never put phone numbers in configuration ({path})."
            )
        values[key] = value
    return values


def _looks_like_phone_key(key: str) -> bool:
    return "phone" in key or "number" in key or "msisdn" in key or "e164" in key


def _looks_like_phone_value(value: str) -> bool:
    digits = sum(1 for char in value if char.isdigit())
    return digits >= 6


def _clean_region(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    cleaned = value.strip().upper()
    return cleaned or None


def _clean_format(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    cleaned = value.strip().lower()
    if cleaned not in ALLOWED_FORMATS:
        raise UsageError(
            f"Unknown output format {value!r}. Use text, json, or csv."
        )
    return cleaned


def _clean_color(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    cleaned = value.strip().lower()
    if cleaned in {"0", "false", "no", "off"}:
        return "never"
    if cleaned in {"1", "true", "yes", "on"}:
        return "always"
    if cleaned not in ALLOWED_COLORS:
        raise UsageError(
            f"Unknown color setting {value!r}. Use auto, always, or never."
        )
    return cleaned


def _clean_lang(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    cleaned = value.strip()
    return cleaned or None


def _clean_int(value: Optional[str]) -> Optional[int]:
    if value is None or not str(value).strip():
        return None
    text = str(value).strip()
    if not text.isdigit():
        raise UsageError(f"Expected a positive integer, got {value!r}.")
    number = int(text)
    if number <= 0:
        raise UsageError("Integer limits must be greater than zero.")
    return number


def _clean_bool(value: Optional[str], default: bool) -> bool:
    if value is None:
        return default
    return _env_truthy(value)


def _env_truthy(value: Optional[str]) -> bool:
    if value is None:
        return False
    return value.strip().lower() in {"1", "true", "yes", "on"}
