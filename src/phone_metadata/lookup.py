"""Inspect phone numbers using local phonenumbers metadata only.

This module must remain offline: no HTTP, DNS, sockets, subprocess lookups,
or writes of submitted numbers to files, caches, or logs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Optional, Sequence

import phonenumbers
from phonenumbers import NumberParseException, PhoneNumber, PhoneNumberType, ValidationResult
from phonenumbers import carrier as carrier_data
from phonenumbers import geocoder
from phonenumbers import timezone as timezone_data

from phone_metadata.constants import (
    CAVEATS,
    INDIA_CAVEATS,
    INTENDED_USE,
    POSSIBLE_NOTE,
    SOURCE_LABEL,
    TYPE_CATEGORY_NOTE,
    VALID_NOTE,
)
from phone_metadata.errors import (
    InvalidNumberError,
    MissingRegionError,
    UnsupportedRegionError,
)
from phone_metadata.sanitize import is_strict_e164, prepare_number_text
from phone_metadata.schema import SCHEMA_VERSION

__all__ = [
    "CompareResult",
    "InspectionResult",
    "NUMBER_TYPE_NAMES",
    "PARSE_REASON_NAMES",
    "POSSIBLE_REASON_NAMES",
    "analyze_number",
    "compare_numbers",
    "inspect_number",
    "normalize_region",
]

_REGION_HINTS = {
    "UK": "GB",
    "EL": "GR",
}

NUMBER_TYPE_NAMES: Mapping[int, str] = {
    PhoneNumberType.FIXED_LINE: "fixed_line",
    PhoneNumberType.MOBILE: "mobile",
    PhoneNumberType.FIXED_LINE_OR_MOBILE: "fixed_line_or_mobile",
    PhoneNumberType.TOLL_FREE: "toll_free",
    PhoneNumberType.PREMIUM_RATE: "premium_rate",
    PhoneNumberType.SHARED_COST: "shared_cost",
    PhoneNumberType.VOIP: "voip",
    PhoneNumberType.PERSONAL_NUMBER: "personal_number",
    PhoneNumberType.PAGER: "pager",
    PhoneNumberType.UAN: "uan",
    PhoneNumberType.VOICEMAIL: "voicemail",
    PhoneNumberType.UNKNOWN: "unknown",
}

PARSE_REASON_NAMES: Mapping[int, str] = {
    NumberParseException.INVALID_COUNTRY_CODE: "invalid_country_code",
    NumberParseException.NOT_A_NUMBER: "not_a_number",
    NumberParseException.TOO_SHORT_AFTER_IDD: "too_short_after_idd",
    NumberParseException.TOO_SHORT_NSN: "too_short",
    NumberParseException.TOO_LONG: "too_long",
}

POSSIBLE_REASON_NAMES: Mapping[int, str] = {
    ValidationResult.IS_POSSIBLE: "is_possible",
    ValidationResult.INVALID_COUNTRY_CODE: "invalid_country_code",
    ValidationResult.TOO_SHORT: "too_short",
    ValidationResult.TOO_LONG: "too_long",
    ValidationResult.IS_POSSIBLE_LOCAL_ONLY: "is_possible_local_only",
    ValidationResult.INVALID_LENGTH: "invalid_length",
}

PARSING_CONTEXT_NOTE = (
    "Supplied --region is a parsing context only; it is not evidence of the "
    "number owner's location."
)
NON_GEO_NOTE = (
    "This number belongs to a non-geographic numbering plan in local metadata. "
    "That is not a country assignment and not a caller's location."
)


@dataclass(frozen=True)
class InspectionResult:
    """Numbering-plan metadata derived from local package data."""

    provided_as: str
    region_option: Optional[str]
    e164: str
    international: str
    national: str
    country_code: int
    region: Optional[str]
    possible: bool
    valid: bool
    number_type: str
    geography_description: Optional[str]
    time_zones: Sequence[str]
    carrier_label: Optional[str]
    non_geographic: bool = False
    possible_reason: Optional[str] = None
    invalid_reason: Optional[str] = None
    unicode_digits_normalized: bool = False
    e164_syntax: bool = False
    strict_e164: bool = False
    extension: Optional[str] = None
    dataset_version: str = "unknown"

    def to_json_dict(self) -> dict[str, Any]:
        carrier_available = bool(self.carrier_label)
        region_label = self.region
        input_block: dict[str, Any] = {
            "provided_as": self.provided_as,
            "region_option": self.region_option,
        }
        if self.provided_as == "national":
            input_block["parsing_context"] = {
                "region": self.region_option,
                "role": "parsing_context",
                "note": PARSING_CONTEXT_NOTE,
            }
        numbering: dict[str, Any] = {
            "country_code": self.country_code,
            "region": region_label,
            "non_geographic": self.non_geographic,
            "possible": self.possible,
            "possible_reason": self.possible_reason,
            "valid": self.valid,
            "invalid_reason": self.invalid_reason,
            "number_type": self.number_type,
            "number_type_note": TYPE_CATEGORY_NOTE,
            "e164_syntax": self.e164_syntax,
            "unicode_digits_normalized": self.unicode_digits_normalized,
        }
        geo_note = "Numbering-plan geography only; not a person's current location."
        if self.non_geographic:
            geo_note = NON_GEO_NOTE
        if self.region == "IN" or self.region_option == "IN":
            geo_note = (
                "India numbering-plan metadata only. Prefixes are not used to infer "
                "state, city, district, telecom circle, or a person's location. "
                "Mobile number portability makes prefix-based claims unreliable."
            )
        extra_caveats = list(CAVEATS)
        if self.strict_e164 or self.e164_syntax:
            extra_caveats.append(
                "E.164 formatting or syntax does not prove that a number is "
                "assigned or active."
            )
        if self.region == "IN" or self.region_option == "IN":
            extra_caveats.extend(INDIA_CAVEATS)
        carrier_note = (
            "Carrier labels come from local package metadata and may be "
            "missing or outdated, especially after number porting."
        )
        if self.region == "IN" or self.region_option == "IN":
            carrier_note = (
                "Carrier labels are static local phonenumbers metadata, not a live "
                "lookup of the current operator. Indian mobile number portability "
                "means a prefix does not identify the current carrier."
            )
        return {
            "schema_version": SCHEMA_VERSION,
            "ok": True,
            "source": SOURCE_LABEL,
            "live_lookup": False,
            "identifies_person": False,
            "intended_use": INTENDED_USE,
            "input": input_block,
            "formats": {
                "e164": self.e164,
                "international": self.international,
                "national": self.national,
            },
            "numbering_plan": numbering,
            "extension": self.extension,
            "possible_note": POSSIBLE_NOTE,
            "valid_note": VALID_NOTE,
            "provenance": {
                "dataset": "phonenumbers",
                "dataset_version": self.dataset_version,
                "source": SOURCE_LABEL,
                "network": False,
            },
            "geography": {
                "description": self.geography_description,
                "time_zones": list(self.time_zones),
                "note": geo_note,
            },
            "carrier": {
                "label": self.carrier_label,
                "available": carrier_available,
                "note": carrier_note,
            },
            "caveats": extra_caveats,
        }

    def field_map(self, *, redact: bool = False) -> dict[str, Any]:
        from phone_metadata.redact import redact_number

        def maybe(value: str) -> str:
            return redact_number(value) if redact else value

        return {
            "e164": maybe(self.e164),
            "international": maybe(self.international),
            "national": maybe(self.national),
            "country_code": self.country_code,
            "region": self.region,
            "possible": self.possible,
            "valid": self.valid,
            "type": self.number_type,
            "time_zones": list(self.time_zones),
            "description": self.geography_description,
            "carrier": self.carrier_label,
            "provided_as": self.provided_as,
            "non_geographic": self.non_geographic,
            "possible_reason": self.possible_reason,
            "extension": maybe(self.extension) if self.extension else self.extension,
        }


@dataclass(frozen=True)
class CompareResult:
    same_normalized: bool

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_VERSION,
            "ok": True,
            "source": SOURCE_LABEL,
            "live_lookup": False,
            "identifies_person": False,
            "same_normalized": self.same_normalized,
            "note": (
                "Comparison uses local parsing and E.164 normalization only. "
                "Neither number is saved or looked up."
            ),
        }


def normalize_region(region: Optional[str]) -> Optional[str]:
    """Validate and normalize a --region value. Does not guess a number's region."""
    if region is None:
        return None

    cleaned = region.strip().upper()
    if not cleaned:
        raise UnsupportedRegionError(
            "The --region value is empty. Use a two-letter numbering-plan "
            "region such as US or GB. Regions are not guessed."
        )

    if cleaned in _REGION_HINTS:
        suggested = _REGION_HINTS[cleaned]
        raise UnsupportedRegionError(
            f"Region {cleaned!r} is ambiguous or unsupported. "
            f"Use --region {suggested} for that numbering plan. "
            "Regions are not guessed."
        )

    if len(cleaned) != 2 or not cleaned.isalpha():
        raise UnsupportedRegionError(
            f"Region {region!r} is not a two-letter ISO 3166-1 alpha-2 code. "
            "Example: --region GB. Regions are not guessed."
        )

    if cleaned not in phonenumbers.SUPPORTED_REGIONS:
        raise UnsupportedRegionError(
            f"Region {cleaned!r} is not a supported numbering-plan region "
            "in the local phonenumbers metadata. Regions are not guessed."
        )

    return cleaned


def inspect_number(
    raw: str,
    region: Optional[str] = None,
    *,
    strict_e164: bool = False,
) -> InspectionResult:
    """Parse ``raw`` against local numbering-plan metadata."""
    text, unicode_digits = prepare_number_text(raw, strict_e164=strict_e164)
    region_option = normalize_region(region)
    provided_as = "international" if text.startswith("+") else "national"

    if provided_as == "national" and region_option is None:
        raise MissingRegionError(
            "National-format numbers require --region "
            "(for example, --region GB). Regions are not guessed."
        )

    try:
        if provided_as == "international":
            parsed = phonenumbers.parse(text, None)
        else:
            parsed = phonenumbers.parse(text, region_option)
    except NumberParseException as exc:
        reason = PARSE_REASON_NAMES.get(exc.error_type)
        detail = _library_parse_message(exc, reason)
        raise InvalidNumberError(detail, reason=reason) from exc

    return _result_from_parsed(
        parsed,
        provided_as,
        region_option,
        unicode_digits_normalized=unicode_digits,
        e164_syntax=is_strict_e164(text),
        strict_e164=strict_e164,
    )


def analyze_number(
    number: str,
    region: Optional[str] = None,
    *,
    strict_e164: bool = False,
) -> dict[str, Any]:
    """Public API for other Python programs.

    Returns numbering-plan metadata as a JSON-serializable dict.
    Performs no network requests and does not write submitted numbers to disk.
    """
    return inspect_number(number, region, strict_e164=strict_e164).to_json_dict()


def compare_numbers(
    first: str,
    second: str,
    region: Optional[str] = None,
    *,
    strict_e164: bool = False,
) -> CompareResult:
    """Return whether two inputs normalize to the same E.164 value locally."""
    left = inspect_number(first, region, strict_e164=strict_e164)
    right = inspect_number(second, region, strict_e164=strict_e164)
    return CompareResult(same_normalized=left.e164 == right.e164)


def _library_parse_message(exc: NumberParseException, reason: Optional[str]) -> str:
    if reason is None:
        return (
            "The input could not be parsed as a phone number using local "
            "numbering-plan metadata. The library did not provide a classified "
            f"reason. ({exc})"
        )
    labels = {
        "invalid_country_code": "invalid country code",
        "not_a_number": "not a number",
        "too_short_after_idd": "too short after international prefix",
        "too_short": "too short",
        "too_long": "too long",
    }
    human = labels.get(reason, reason)
    return (
        "The input could not be parsed as a phone number using local "
        f"numbering-plan metadata: {human}."
    )


def _possible_reason_name(code: int) -> Optional[str]:
    return POSSIBLE_REASON_NAMES.get(code)


def _result_from_parsed(
    parsed: PhoneNumber,
    provided_as: str,
    region_option: Optional[str],
    *,
    unicode_digits_normalized: bool,
    e164_syntax: bool,
    strict_e164: bool,
) -> InspectionResult:
    region = phonenumbers.region_code_for_number(parsed) or None
    if region == "ZZ":
        region = None
    type_code = phonenumbers.number_type(parsed)
    number_type = NUMBER_TYPE_NAMES.get(type_code, "unknown")

    non_geo_entity = region == "001"
    geographical = phonenumbers.is_number_geographical(parsed)
    non_geographic = non_geo_entity or not geographical

    description = None
    if not non_geo_entity:
        # Do not report prefix-derived city/state/circle for India.
        if region == "IN" or region_option == "IN":
            description = None
        else:
            description = geocoder.description_for_number(parsed, "en") or None
            if not description:
                country_name = geocoder.country_name_for_number(parsed, "en") or None
                description = country_name or None

    zones = tuple(timezone_data.time_zones_for_number(parsed) or ())
    if non_geo_entity:
        zones = ()

    carrier_name = (carrier_data.name_for_number(parsed, "en") or "").strip() or None

    country_code = parsed.country_code
    if country_code is None:
        raise InvalidNumberError(
            "The input could not be parsed as a phone number using local "
            "numbering-plan metadata.",
            reason="not_a_number",
        )

    possible = phonenumbers.is_possible_number(parsed)
    valid = phonenumbers.is_valid_number(parsed)
    reason_code = phonenumbers.is_possible_number_with_reason(parsed)
    possible_reason = _possible_reason_name(reason_code)
    invalid_reason: Optional[str] = None
    if not valid:
        if possible_reason and possible_reason != "is_possible":
            invalid_reason = possible_reason
        else:
            invalid_reason = None

    display_region = region
    if non_geo_entity:
        display_region = "001"

    return InspectionResult(
        provided_as=provided_as,
        region_option=region_option,
        e164=phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164),
        international=phonenumbers.format_number(
            parsed, phonenumbers.PhoneNumberFormat.INTERNATIONAL
        ),
        national=phonenumbers.format_number(
            parsed, phonenumbers.PhoneNumberFormat.NATIONAL
        ),
        country_code=int(country_code),
        region=display_region,
        possible=possible,
        valid=valid,
        number_type=number_type,
        geography_description=description,
        time_zones=zones,
        carrier_label=carrier_name,
        non_geographic=non_geographic,
        possible_reason=possible_reason,
        invalid_reason=invalid_reason,
        unicode_digits_normalized=unicode_digits_normalized,
        e164_syntax=e164_syntax,
        strict_e164=strict_e164,
        extension=(parsed.extension or None),
        dataset_version=str(getattr(phonenumbers, "__version__", "unknown")),
    )
