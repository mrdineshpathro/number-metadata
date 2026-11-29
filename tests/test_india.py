"""India (IN / +91) tests using upstream libphonenumber example numbers only."""

from __future__ import annotations

import json
import unicodedata

import phonenumbers
import pytest
from phonenumbers import PhoneNumberFormat, PhoneNumberType

from phone_metadata.constants import EXIT_MISSING_REGION, EXIT_OK
from phone_metadata.errors import InvalidNumberError, MissingRegionError
from phone_metadata.lookup import inspect_number
from phone_metadata.schema import SCHEMA_VERSION
from tests.conftest import run_cli


def _in_example(number_type: int):
    example = phonenumbers.example_number_for_type("IN", number_type)
    if example is None:
        pytest.skip("local phonenumbers metadata has no IN example for this type")
    return example


def _fmt(num, fmt: int) -> str:
    return phonenumbers.format_number(num, fmt)


def test_india_international_example_mobile() -> None:
    example = _in_example(PhoneNumberType.MOBILE)
    e164 = _fmt(example, PhoneNumberFormat.E164)
    international = _fmt(example, PhoneNumberFormat.INTERNATIONAL)
    result = inspect_number(international)
    assert result.country_code == 91
    assert result.region == "IN"
    assert result.e164 == e164
    assert result.e164.startswith("+91")
    assert set(result.e164[1:]).issubset(set("0123456789"))
    assert result.possible is True
    payload = result.to_json_dict()
    assert payload["schema_version"] == SCHEMA_VERSION
    assert payload["numbering_plan"]["region"] == "IN"
    assert "portability" in " ".join(payload["caveats"]).lower()
    assert payload["geography"]["description"] is None
    assert "telecom circle" in payload["geography"]["note"].lower() or "prefix" in payload["geography"]["note"].lower()


def test_india_national_requires_region() -> None:
    example = _in_example(PhoneNumberType.MOBILE)
    national = _fmt(example, PhoneNumberFormat.NATIONAL)
    with pytest.raises(MissingRegionError):
        inspect_number(national)
    code, stdout, stderr = run_cli(national, "--no-banner")
    assert code == EXIT_MISSING_REGION
    assert stdout == ""
    assert "--region" in stderr


def test_india_national_with_region_in() -> None:
    example = _in_example(PhoneNumberType.MOBILE)
    national = _fmt(example, PhoneNumberFormat.NATIONAL)
    e164 = _fmt(example, PhoneNumberFormat.E164)
    result = inspect_number(national, region="IN")
    assert result.e164 == e164
    assert result.region == "IN"
    assert result.provided_as == "national"
    assert result.region_option == "IN"
    payload = result.to_json_dict()
    assert payload["input"]["parsing_context"]["region"] == "IN"
    assert "owner" in payload["input"]["parsing_context"]["note"].lower()


def test_india_invalid_example_from_library() -> None:
    invalid = phonenumbers.invalid_example_number("IN")
    if invalid is None:
        pytest.skip("no invalid IN example in local metadata")
    raw = _fmt(invalid, PhoneNumberFormat.E164)
    try:
        result = inspect_number(raw)
    except InvalidNumberError:
        return
    assert result.valid is False


def test_india_devanagari_digits_normalize_to_ascii_e164() -> None:
    example = _in_example(PhoneNumberType.MOBILE)
    national = _fmt(example, PhoneNumberFormat.NATIONAL)
    e164 = _fmt(example, PhoneNumberFormat.E164)
    mapped = []
    for char in national:
        if char.isdigit() and char in "0123456789":
            mapped.append(chr(0x0966 + int(char)))
        else:
            mapped.append(char)
    devanagari = "".join(mapped)
    assert any(unicodedata.digit(ch) >= 0 for ch in devanagari if ch.isdecimal() and ch not in "0123456789")
    result = inspect_number(devanagari, region="IN")
    assert result.unicode_digits_normalized is True
    assert result.e164 == e164
    assert all(ch in "+0123456789" for ch in result.e164)


def test_india_json_and_redact() -> None:
    example = _in_example(PhoneNumberType.MOBILE)
    e164 = _fmt(example, PhoneNumberFormat.E164)
    code, stdout, stderr = run_cli(e164, "--json", "--redact", "--no-banner")
    assert code == EXIT_OK
    payload = json.loads(stdout)
    assert payload["numbering_plan"]["region"] == "IN"
    assert payload["numbering_plan"]["country_code"] == 91
    assert e164 not in stdout
    assert e164 not in stderr
    assert payload["formats"]["e164"].startswith("+")
    assert "X" in payload["formats"]["e164"]


def test_india_batch_jsonl() -> None:
    example = _in_example(PhoneNumberType.MOBILE)
    e164 = _fmt(example, PhoneNumberFormat.E164)
    national = _fmt(example, PhoneNumberFormat.NATIONAL)
    stdin = f"{e164}\n{national}\n"
    code, stdout, _ = run_cli(
        "--batch-stdin",
        "--region",
        "IN",
        "--format",
        "jsonl",
        "--no-banner",
        stdin_text=stdin,
    )
    assert code == EXIT_OK
    rows = [json.loads(line) for line in stdout.splitlines() if line.strip()]
    assert len(rows) == 2
    assert rows[0]["ok"] is True
    assert rows[0]["e164"] == e164
    assert rows[1]["ok"] is True
    assert rows[1]["e164"] == e164


def test_india_catalog_and_doctor() -> None:
    code, stdout, _ = run_cli("--region-info", "IN", "--json", "--no-banner")
    assert code == EXIT_OK
    info = json.loads(stdout)
    assert info["region"] == "IN"
    assert info["calling_code"] == 91
    assert info["supported"] is True
    assert "mobile" in info["number_type_categories"]
    cc_code, cc_out, _ = run_cli("--calling-code-info", "91", "--json", "--no-banner")
    assert cc_code == EXIT_OK
    cc = json.loads(cc_out)
    assert cc["calling_code"] == 91
    assert "IN" in cc["regions"]
    dcode, dout, _ = run_cli("--doctor", "--json", "--no-banner")
    assert dcode == EXIT_OK
    doctor = json.loads(dout)
    assert doctor["india"]["supported"] is True
    assert doctor["india"]["calling_code"] == 91


def test_india_does_not_claim_city_from_prefix() -> None:
    example = _in_example(PhoneNumberType.FIXED_LINE)
    e164 = _fmt(example, PhoneNumberFormat.E164)
    code, stdout, _ = run_cli(e164, "--no-banner")
    assert code == EXIT_OK
    lower = stdout.lower()
    assert "madhya pradesh" not in lower
    assert "telecom circle" in lower or "portability" in lower
    assert "alot" not in lower


def test_hindi_labels_do_not_change_json_keys() -> None:
    example = _in_example(PhoneNumberType.MOBILE)
    e164 = _fmt(example, PhoneNumberFormat.E164)
    code, stdout, _ = run_cli(e164, "--language", "hi", "--no-banner")
    assert code == EXIT_OK
    assert "नंबरिंग" in stdout or "प्रारूप" in stdout
    jcode, jout, _ = run_cli(e164, "--language", "hi", "--json", "--no-banner")
    assert jcode == EXIT_OK
    payload = json.loads(jout)
    assert "formats" in payload
    assert "numbering_plan" in payload
    assert payload["formats"]["e164"] == e164


def test_india_self_test_and_explain() -> None:
    code, stdout, _ = run_cli("--self-test", "--no-banner")
    assert code == EXIT_OK
    assert "india_region_in_metadata" in stdout
    ecode, eout, _ = run_cli("--explain", "--no-banner")
    assert ecode == EXIT_OK
    assert "portability" in eout.lower()
    assert "--region IN" in eout


def test_india_toll_free_example_from_library() -> None:
    example = _in_example(PhoneNumberType.TOLL_FREE)
    e164 = _fmt(example, PhoneNumberFormat.E164)
    result = inspect_number(e164)
    assert result.country_code == 91
    assert result.region == "IN"
    assert result.number_type == "toll_free"
    assert result.e164 == e164


def test_display_digits_native_is_display_only() -> None:
    example = _in_example(PhoneNumberType.MOBILE)
    e164 = _fmt(example, PhoneNumberFormat.E164)
    code, stdout, _ = run_cli(
        e164, "--display-digits", "native", "--no-banner"
    )
    assert code == EXIT_OK
    assert e164 in stdout  # E.164 stays ASCII
    assert "८" in stdout or "१" in stdout  # national/international display
    jcode, jout, _ = run_cli(
        e164, "--display-digits", "native", "--json", "--no-banner"
    )
    payload = json.loads(jout)
    assert payload["formats"]["e164"] == e164
    assert all(ch in "+0123456789" for ch in payload["formats"]["e164"])
