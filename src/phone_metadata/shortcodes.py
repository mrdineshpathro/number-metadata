"""Short-number analysis from local libphonenumber short-number metadata.

Results are plan-based only. They are not proof that a code is active,
reachable, or supported by a particular carrier. This module never suggests
calling a short code.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

import phonenumbers
from phonenumbers import NumberParseException, PhoneNumber
from phonenumbers import shortnumberinfo as short_info

from phone_metadata.constants import SOURCE_LABEL, TYPE_CATEGORY_NOTE
from phone_metadata.errors import InvalidNumberError, MissingRegionError
from phone_metadata.lookup import normalize_region

__all__ = ["SHORT_COST_NAMES", "ShortCodeResult", "inspect_short_number"]

SHORT_COST_NAMES = {
    short_info.ShortNumberCost.TOLL_FREE: "toll_free",
    short_info.ShortNumberCost.STANDARD_RATE: "standard_rate",
    short_info.ShortNumberCost.PREMIUM_RATE: "premium_rate",
    short_info.ShortNumberCost.UNKNOWN_COST: "unknown_cost",
}

SHORT_CAVEATS = (
    "This is short-number numbering-plan metadata from the local phonenumbers "
    "dataset. It is not a live lookup and does not identify a person.",
    "A match against the plan is not proof that the code is active, reachable, "
    "or supported by a particular carrier.",
    "An expected-cost category does not establish a call's actual price or service.",
    "This tool does not recommend calling any short code.",
)


@dataclass(frozen=True)
class ShortCodeResult:
    region: str
    national_number: str
    possible: bool
    valid: bool
    emergency: bool
    connects_to_emergency: bool
    carrier_specific: bool
    sms_service: bool
    expected_cost: str

    def to_json_dict(self, *, redacted_national: Optional[str] = None) -> dict[str, Any]:
        national = redacted_national if redacted_national is not None else self.national_number
        return {
            "ok": True,
            "source": SOURCE_LABEL,
            "live_lookup": False,
            "identifies_person": False,
            "kind": "short_code",
            "region": self.region,
            "national_number": national,
            "possible": self.possible,
            "valid": self.valid,
            "emergency": self.emergency,
            "connects_to_emergency": self.connects_to_emergency,
            "carrier_specific": self.carrier_specific,
            "sms_service": self.sms_service,
            "expected_cost": self.expected_cost,
            "number_type_note": TYPE_CATEGORY_NOTE,
            "never_suggests_calling": True,
            "caveats": list(SHORT_CAVEATS),
        }

    def field_map(self, *, redact: bool = False) -> dict[str, Any]:
        from phone_metadata.redact import redact_number

        national = (
            redact_number(self.national_number, keep_last=1)
            if redact
            else self.national_number
        )
        return {
            "region": self.region,
            "national": national,
            "possible": self.possible,
            "valid": self.valid,
            "type": "short_code",
            "carrier": None,
            "provided_as": "short_code",
        }


def inspect_short_number(raw: str, region: Optional[str]) -> ShortCodeResult:
    text = (raw or "").strip()
    if not text:
        raise InvalidNumberError("No short code was provided.")
    if not any(char.isdigit() for char in text):
        raise InvalidNumberError(
            "The input could not be parsed as a short code using local "
            "numbering-plan metadata: no digits were found."
        )
    region_option = normalize_region(region)
    if region_option is None:
        raise MissingRegionError(
            "Short-code analysis requires --region (for example, --region US). "
            "Regions are not guessed. Results are plan-based metadata only."
        )
    try:
        parsed = phonenumbers.parse(text, region_option)
    except NumberParseException as exc:
        raise InvalidNumberError(
            "The input could not be parsed as a short code using local "
            f"numbering-plan metadata: {exc}"
        ) from exc
    return _from_parsed(parsed, text, region_option)


def _from_parsed(parsed: PhoneNumber, original: str, region: str) -> ShortCodeResult:
    national = phonenumbers.national_significant_number(parsed)
    cost = short_info.expected_cost_for_region(parsed, region)
    digits_only = "".join(char for char in original if char.isdigit())
    emergency = short_info.is_emergency_number(
        original, region
    ) or short_info.is_emergency_number(digits_only, region)
    connects = short_info.connects_to_emergency_number(
        original, region
    ) or short_info.connects_to_emergency_number(digits_only, region)
    return ShortCodeResult(
        region=region,
        national_number=national,
        possible=short_info.is_possible_short_number_for_region(parsed, region),
        valid=short_info.is_valid_short_number_for_region(parsed, region),
        emergency=bool(emergency),
        connects_to_emergency=bool(connects),
        carrier_specific=short_info.is_carrier_specific_for_region(parsed, region),
        sms_service=short_info.is_sms_service_for_region(parsed, region),
        expected_cost=SHORT_COST_NAMES.get(cost, "unknown_cost"),
    )
