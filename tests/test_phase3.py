"""Phase 3: strict E.164, validation reasons, batch, doctor, API, schema."""

from __future__ import annotations

import json

from phone_metadata import analyze_number, compare_numbers
from phone_metadata.constants import (
    EXIT_INVALID_NUMBER,
    EXIT_OK,
    EXIT_USAGE,
)
from phone_metadata.lookup import inspect_number
from phone_metadata.schema import SCHEMA_VERSION
from tests.conftest import run_cli

# Documented synthetic/test inputs only (NANPA 555, UK 7946 drama, lib example).
US_FICTIONAL = "+1 202 555 0123"
US_FICTIONAL_E164 = "+12025550123"
UK_DRAMA = "020 7946 0018"
NON_GEO_EXAMPLE = "+80012345678"


def test_schema_version_in_json() -> None:
    code, stdout, _ = run_cli(US_FICTIONAL, "--json", "--no-banner")
    assert code == EXIT_OK
    payload = json.loads(stdout)
    assert payload["schema_version"] == SCHEMA_VERSION
    assert isinstance(payload["schema_version"], int)
    assert payload["numbering_plan"]["possible_reason"]
    assert "non_geographic" in payload["numbering_plan"]


def test_strict_e164_rejects_spaces() -> None:
    code, stdout, stderr = run_cli(
        US_FICTIONAL, "--strict-e164", "--no-banner"
    )
    assert code == EXIT_INVALID_NUMBER
    assert "strict" in stderr.lower() or "spaces" in stderr.lower()
    code_ok, out, _ = run_cli(
        US_FICTIONAL_E164, "--strict-e164", "--json", "--no-banner"
    )
    assert code_ok == EXIT_OK
    payload = json.loads(out)
    assert payload["numbering_plan"]["e164_syntax"] is True
    assert payload["numbering_plan"]["valid"] is True


def test_validation_reason_too_short() -> None:
    code, stdout, _ = run_cli("+12", "--json", "--no-banner")
    assert code == EXIT_INVALID_NUMBER
    payload = json.loads(stdout)
    assert payload["ok"] is False
    assert payload["error"]["reason"] in {"too_short", "too_short_after_idd", "not_a_number"}
    assert payload["error"]["reason"] is not None


def test_non_geographic_example_number() -> None:
    result = inspect_number(NON_GEO_EXAMPLE)
    assert result.non_geographic is True
    assert result.region == "001"
    code, stdout, _ = run_cli(NON_GEO_EXAMPLE, "--no-banner")
    assert code == EXIT_OK
    assert "non-geographic" in stdout.lower()
    assert "not a country" in stdout.lower() or "not a caller" in stdout.lower()


def test_parsing_context_for_national_input() -> None:
    code, stdout, _ = run_cli(UK_DRAMA, "--region", "GB", "--json", "--no-banner")
    assert code == EXIT_OK
    payload = json.loads(stdout)
    assert payload["input"]["provided_as"] == "national"
    assert payload["input"]["parsing_context"]["region"] == "GB"
    assert "owner" in payload["input"]["parsing_context"]["note"].lower()
    text_code, text_out, _ = run_cli(UK_DRAMA, "--region", "GB", "--no-banner")
    assert text_code == EXIT_OK
    assert "Parsing context" in text_out
    assert "not evidence" in text_out.lower() or "not the number owner" in text_out.lower()


def test_check_exit_codes() -> None:
    code, _, _ = run_cli(US_FICTIONAL, "--check", "--no-banner")
    assert code == EXIT_OK
    code_bad, _, _ = run_cli("+12", "--check", "--no-banner")
    assert code_bad == EXIT_INVALID_NUMBER
    code_usage, _, _ = run_cli("--check", "--no-banner")
    assert code_usage == EXIT_USAGE


def test_compare_same_normalized() -> None:
    code, stdout, _ = run_cli(
        "--compare", US_FICTIONAL, US_FICTIONAL_E164, "--no-banner"
    )
    assert code == EXIT_OK
    assert "yes" in stdout.lower()
    assert "202555" not in stdout.replace(" ", "")
    payload_code, payload_out, _ = run_cli(
        "--compare", US_FICTIONAL, "+1 202 555 9999", "--json", "--no-banner"
    )
    assert payload_code == EXIT_OK
    payload = json.loads(payload_out)
    assert payload["same_normalized"] is False
    assert "formats" not in payload


def test_batch_find_duplicates_redact() -> None:
    stdin = f"{US_FICTIONAL}\n{US_FICTIONAL_E164}\n+44 20 7946 0018\n"
    code, stdout, _ = run_cli(
        "--batch",
        "--find-duplicates",
        "--redact",
        "--no-banner",
        stdin_text=stdin,
    )
    assert code == EXIT_OK
    assert "lines 1, 2" in stdout or "lines 1,2" in stdout.replace(" ", "")
    assert US_FICTIONAL_E164 not in stdout
    assert "X" in stdout


def test_batch_line_too_long_continues() -> None:
    stdin = f"{US_FICTIONAL}\n{'9' * 80}\n+442079460018\n"
    code, stdout, _ = run_cli(
        "--batch",
        "--max-line-length",
        "40",
        "--json",
        "--no-banner",
        stdin_text=stdin,
    )
    assert code == EXIT_OK
    payload = json.loads(stdout)
    assert payload["limits"]["over_length_lines_continue"] is True
    statuses = {row["line"]: row["ok"] for row in payload["results"]}
    assert statuses[1] is True
    assert statuses[2] is False
    assert statuses[3] is True


def test_batch_max_entries_stops() -> None:
    stdin = f"{US_FICTIONAL}\n{US_FICTIONAL}\n{US_FICTIONAL}\n"
    code, stdout, _ = run_cli(
        "--batch",
        "--max-batch-entries",
        "1",
        "--json",
        "--no-banner",
        stdin_text=stdin,
    )
    assert code == EXIT_USAGE
    payload = json.loads(stdout)
    assert payload["limits"]["stopped_after_over_limit_entry"] is True
    assert payload["limits"]["truncated"] is True
    assert len(payload["results"]) == 1


def test_control_characters_rejected_not_displayed() -> None:
    sneaky = "+12025550123\x1b[31m"
    code, stdout, stderr = run_cli(sneaky, "--no-banner")
    assert code == EXIT_INVALID_NUMBER
    assert "\x1b" not in stdout
    assert "\x1b" not in stderr
    assert "control" in stderr.lower()


def test_invisible_bidi_rejected() -> None:
    sneaky = "+12025550123\u202e"
    code, _stdout, stderr = run_cli(sneaky, "--no-banner")
    assert code == EXIT_INVALID_NUMBER
    assert "invisible" in stderr.lower() or "bidi" in stderr.lower()
    assert "not modified" in stderr.lower()


def test_unicode_decimal_digits_documented() -> None:
    # Fullwidth digits for the synthetic 555 number.
    fullwidth = "+" + "".join(chr(0xFF10 + int(d)) for d in "12025550123")
    result = inspect_number(fullwidth)
    assert result.e164 == US_FICTIONAL_E164
    assert result.unicode_digits_normalized is True


def test_doctor_no_number_no_sensitive_paths() -> None:
    code, stdout, _ = run_cli("--doctor", "--no-banner")
    assert code == EXIT_OK
    assert "phonenumbers" in stdout
    assert "Network" in stdout or "network" in stdout.lower()
    assert "/home/" not in stdout
    json_code, json_out, _ = run_cli("--doctor", "--json", "--no-banner")
    assert json_code == EXIT_OK
    payload = json.loads(json_out)
    assert payload["network"] is False
    assert payload["phonenumbers"]["local_metadata"] is True
    assert "number" not in json_out.lower() or "phone_metadata" in json_out


def test_analyze_number_public_api() -> None:
    payload = analyze_number(US_FICTIONAL)
    assert payload["ok"] is True
    assert payload["formats"]["e164"] == US_FICTIONAL_E164
    assert payload["schema_version"] == SCHEMA_VERSION
    compared = compare_numbers(US_FICTIONAL, US_FICTIONAL_E164)
    assert compared.same_normalized is True


def test_plain_output_has_no_controls_or_decoration() -> None:
    code, stdout, stderr = run_cli(US_FICTIONAL, "--plain", "--no-banner")
    assert code == EXIT_OK
    assert "\033" not in stdout
    assert "\x1b" not in stdout
    assert "—" not in stdout
    assert "Numbering-plan metadata" in stdout
    assert stderr == ""


def test_check_batch_invalid_plan() -> None:
    stdin = f"{US_FICTIONAL}\n+12\n"
    code, stdout, _ = run_cli(
        "--batch", "--check", "--no-banner", stdin_text=stdin
    )
    assert code == EXIT_INVALID_NUMBER
    assert "1:" in stdout
    assert "2:" in stdout
