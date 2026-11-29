"""Unit tests for local numbering-plan inspection."""

from __future__ import annotations

import pytest

from phone_metadata.constants import EXIT_INVALID_NUMBER, EXIT_MISSING_REGION, EXIT_UNSUPPORTED_REGION
from phone_metadata.errors import InvalidNumberError, MissingRegionError, UnsupportedRegionError
from phone_metadata.lookup import inspect_number, normalize_region


def test_international_input_parses_without_region() -> None:
    result = inspect_number("+1 202 555 0123")
    assert result.provided_as == "international"
    assert result.region_option is None
    assert result.e164 == "+12025550123"
    assert result.country_code == 1
    assert result.region == "US"
    assert result.possible is True
    assert result.valid is True
    assert result.number_type in {"fixed_line", "fixed_line_or_mobile"}
    assert result.time_zones
    assert "America/New_York" in result.time_zones
    assert result.geography_description
    payload = result.to_json_dict()
    assert payload["ok"] is True
    assert payload["live_lookup"] is False
    assert payload["identifies_person"] is False
    assert payload["source"] == "local-numbering-plan-metadata"


def test_national_input_with_region() -> None:
    result = inspect_number("020 7946 0018", region="GB")
    assert result.provided_as == "national"
    assert result.region_option == "GB"
    assert result.e164.startswith("+44")
    assert result.country_code == 44
    assert result.region == "GB"
    assert result.possible is True
    assert result.valid is True


def test_national_input_without_region() -> None:
    with pytest.raises(MissingRegionError) as excinfo:
        inspect_number("020 7946 0018")
    assert excinfo.value.exit_code == EXIT_MISSING_REGION
    assert "not guessed" in str(excinfo.value).lower()
    assert "--region" in str(excinfo.value)


def test_invalid_input() -> None:
    with pytest.raises(InvalidNumberError) as excinfo:
        inspect_number("not-a-number")
    assert excinfo.value.exit_code == EXIT_INVALID_NUMBER

    with pytest.raises(InvalidNumberError) as excinfo:
        inspect_number("+not-a-number")
    assert excinfo.value.exit_code == EXIT_INVALID_NUMBER

    with pytest.raises(InvalidNumberError) as excinfo:
        inspect_number("abc-def", region="US")
    assert excinfo.value.exit_code == EXIT_INVALID_NUMBER


def test_empty_input() -> None:
    with pytest.raises(InvalidNumberError):
        inspect_number("   ")


def test_unsupported_region() -> None:
    with pytest.raises(UnsupportedRegionError) as excinfo:
        inspect_number("020 7946 0018", region="XX")
    assert excinfo.value.exit_code == EXIT_UNSUPPORTED_REGION


def test_ambiguous_uk_region_is_not_guessed() -> None:
    with pytest.raises(UnsupportedRegionError) as excinfo:
        inspect_number("020 7946 0018", region="UK")
    assert "GB" in str(excinfo.value)
    assert "not guessed" in str(excinfo.value).lower()


def test_normalize_region_accepts_lowercase() -> None:
    assert normalize_region("gb") == "GB"


def test_carrier_field_only_when_available() -> None:
    result = inspect_number("+1 202 555 0123")
    payload = result.to_json_dict()["carrier"]
    if result.carrier_label:
        assert payload["available"] is True
        assert payload["label"] == result.carrier_label
    else:
        assert payload["available"] is False
        assert payload["label"] is None
    assert "porting" in payload["note"]
