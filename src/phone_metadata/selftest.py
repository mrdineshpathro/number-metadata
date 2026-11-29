"""Built-in checks using synthetic/drama numbers only. No network. No files."""

from __future__ import annotations

from typing import Any

import phonenumbers

from phone_metadata import __version__, analyze_number
from phone_metadata.errors import MissingRegionError
from phone_metadata.lookup import inspect_number
from phone_metadata.schema import SCHEMA_VERSION

__all__ = ["run_self_test"]


def run_self_test() -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    def record(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": ok, "detail": detail})

    us = inspect_number("+1 202 555 0123")
    record(
        "us_drama_555",
        us.e164 == "+12025550123" and us.valid and us.region == "US",
        "NANPA 555 drama number parses from local metadata",
    )
    gb = inspect_number("020 7946 0018", "GB")
    record(
        "gb_drama_7946",
        gb.e164.startswith("+44") and gb.region == "GB",
        "UK 7946 drama number with --region GB",
    )
    try:
        inspect_number("020 7946 0018")
        record("national_requires_region", False, "national input was accepted without region")
    except MissingRegionError:
        record("national_requires_region", True, "national input without region is rejected")

    ext = inspect_number("+1 202 555 0123 ext 99")
    record(
        "extension_separated",
        ext.e164 == "+12025550123" and ext.extension == "99",
        "extension is reported separately from E.164",
    )
    payload = analyze_number("+1 202 555 0123")
    record(
        "json_schema",
        payload.get("schema_version") == SCHEMA_VERSION and payload.get("live_lookup") is False,
        "analyze_number returns versioned offline JSON",
    )
    record(
        "dataset_present",
        bool(phonenumbers.SUPPORTED_REGIONS) and bool(getattr(phonenumbers, "__version__", "")),
        "local phonenumbers metadata is installed",
    )
    record(
        "no_network_flag",
        payload.get("provenance", {}).get("network") is False,
        "provenance states no network",
    )
    record(
        "india_region_in_metadata",
        "IN" in phonenumbers.SUPPORTED_REGIONS
        and phonenumbers.country_code_for_region("IN") == 91,
        "installed metadata recognizes region IN and calling code 91",
    )
    in_example = phonenumbers.example_number_for_type(
        "IN", phonenumbers.PhoneNumberType.MOBILE
    )
    if in_example is not None:
        in_e164 = phonenumbers.format_number(
            in_example, phonenumbers.PhoneNumberFormat.E164
        )
        in_national = phonenumbers.format_number(
            in_example, phonenumbers.PhoneNumberFormat.NATIONAL
        )
        parsed_in = inspect_number(in_e164)
        parsed_nat = inspect_number(in_national, "IN")
        record(
            "india_example_mobile",
            parsed_in.region == "IN"
            and parsed_in.country_code == 91
            and parsed_nat.e164 == parsed_in.e164,
            "libphonenumber IN mobile example parses internationally and with --region IN",
        )
    else:
        record(
            "india_example_mobile",
            False,
            "local metadata did not provide an IN mobile example number",
        )
    ok = all(item["ok"] for item in checks)
    return {
        "ok": ok,
        "schema_version": SCHEMA_VERSION,
        "phone_metadata": __version__,
        "phonenumbers": getattr(phonenumbers, "__version__", "unknown"),
        "network": False,
        "checks": checks,
        "note": "Self-test uses only documented synthetic/drama numbers. No network, no files.",
    }
