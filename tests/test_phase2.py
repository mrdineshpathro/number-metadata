"""Phase 2: catalog, short codes, CSV, fields, config, i18n, packaging files."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest

from phone_metadata.constants import EXIT_MISSING_REGION, EXIT_OK, EXIT_UNSUPPORTED_REGION, EXIT_USAGE
from phone_metadata.redact import redact_number
from tests.conftest import run_cli

REPO = Path(__file__).resolve().parents[1]


def test_list_regions_includes_us_and_gb() -> None:
    code, stdout, _stderr = run_cli("--list-regions", "--no-banner")
    assert code == EXIT_OK
    assert "US" in stdout
    assert "GB" in stdout
    assert "ISO" in stdout


def test_list_regions_json() -> None:
    code, stdout, stderr = run_cli("--list-regions", "--json")
    assert code == EXIT_OK
    payload = json.loads(stdout)
    assert payload["ok"] is True
    assert payload["live_lookup"] is False
    regions = {row["region"]: row for row in payload["regions"]}
    assert regions["US"]["calling_code"] == 1
    assert regions["US"]["shared_calling_code"] is True
    assert regions["GB"]["calling_code"] == 44
    assert "https://github.com" in stderr
    assert "https://github.com" not in stdout


def test_calling_code_info_flags_shared_nanpa() -> None:
    code, stdout, _stderr = run_cli("--calling-code-info", "1", "--no-banner")
    assert code == EXIT_OK
    assert "US" in stdout
    assert "CA" in stdout
    assert "does not identify" in stdout.lower()
    payload_code, payload_out, _ = run_cli("--calling-code-info", "+1", "--json", "--no-banner")
    assert payload_code == EXIT_OK
    payload = json.loads(payload_out)
    assert payload["shared"] is True
    assert payload["calling_code"] == 1
    assert "US" in payload["regions"]
    assert "CA" in payload["regions"]


def test_calling_code_info_unknown() -> None:
    code, _stdout, stderr = run_cli("--calling-code-info", "99999", "--no-banner")
    assert code == EXIT_UNSUPPORTED_REGION
    assert "not present" in stderr.lower() or "calling code" in stderr.lower()


def test_region_info_gb_has_categories_not_subscriber_numbers() -> None:
    code, stdout, _stderr = run_cli("--region-info", "GB", "--no-banner")
    assert code == EXIT_OK
    assert "GB" in stdout
    assert "+44" in stdout
    assert "fixed_line" in stdout
    assert "mobile" in stdout
    assert "toll_free" in stdout
    assert "7400123456" not in stdout
    assert "7946" not in stdout
    json_code, json_out, _ = run_cli("--region-info", "GB", "--json", "--no-banner")
    assert json_code == EXIT_OK
    payload = json.loads(json_out)
    assert payload["region"] == "GB"
    assert payload["calling_code"] == 44
    assert "fixed_line" in payload["number_type_categories"]
    assert "number_type_note" in payload


def test_short_code_requires_region() -> None:
    code, stdout, stderr = run_cli("911", "--short", "--no-banner")
    assert code == EXIT_MISSING_REGION
    assert stdout == ""
    assert "--region" in stderr


def test_short_code_us_911() -> None:
    code, stdout, _stderr = run_cli("911", "--region", "US", "--short", "--no-banner")
    assert code == EXIT_OK
    lower = stdout.lower()
    assert "short" in lower
    assert "does not recommend calling" in lower
    assert "not a live lookup" in lower
    json_code, json_out, _ = run_cli(
        "911", "--region", "US", "--short", "--json", "--no-banner"
    )
    assert json_code == EXIT_OK
    payload = json.loads(json_out)
    assert payload["kind"] == "short_code"
    assert payload["region"] == "US"
    assert payload["possible"] is True
    assert payload["valid"] is True
    assert payload["emergency"] is True
    assert payload["never_suggests_calling"] is True
    assert payload["expected_cost"] in {
        "toll_free",
        "standard_rate",
        "premium_rate",
        "unknown_cost",
    }


def test_number_type_note_in_output() -> None:
    code, stdout, _ = run_cli("+1 800 234 5678", "--no-banner")
    assert code == EXIT_OK
    assert "toll free" in stdout.lower() or "toll_free" in stdout.lower()
    assert "does not establish a call's actual price" in stdout.lower()


def test_fields_selection() -> None:
    code, stdout, stderr = run_cli(
        "+44 20 7946 0018",
        "--fields",
        "type,region,valid",
        "--no-banner",
    )
    assert code == EXIT_OK
    assert stderr == ""
    assert "type:" in stdout
    assert "region:" in stdout
    assert "valid:" in stdout
    assert "E.164" not in stdout
    assert "+442079460018" not in stdout


def test_fields_json() -> None:
    code, stdout, _ = run_cli(
        "+44 20 7946 0018",
        "--fields",
        "type,region,valid",
        "--json",
        "--no-banner",
    )
    assert code == EXIT_OK
    payload = json.loads(stdout)
    assert set(payload.keys()) >= {"ok", "type", "region", "valid"}
    assert payload["region"] == "GB"
    assert payload["valid"] is True
    assert "formats" not in payload


def test_unknown_field_is_usage_error() -> None:
    code, _stdout, stderr = run_cli(
        "+1 202 555 0123", "--fields", "owner,region", "--no-banner"
    )
    assert code == EXIT_USAGE
    assert "owner" in stderr
    assert "type" in stderr.lower() or "Available" in stderr or "available" in stderr


def test_csv_output_to_stdout_only() -> None:
    code, stdout, stderr = run_cli(
        "+1 202 555 0123", "--format", "csv", "--no-banner"
    )
    assert code == EXIT_OK
    assert stderr == ""
    rows = list(csv.DictReader(io.StringIO(stdout)))
    assert len(rows) == 1
    assert rows[0]["e164"] == "+12025550123"
    assert rows[0]["region"] == "US"
    assert rows[0]["valid"] in {"true", "True"}
    assert not (REPO / "+12025550123.csv").exists()


def test_csv_and_json_redact() -> None:
    code, stdout, _ = run_cli(
        "+1 202 555 0123", "--format", "csv", "--redact", "--no-banner"
    )
    assert code == EXIT_OK
    assert "+12025550123" not in stdout
    assert "202555" not in stdout.replace("-", "").replace(" ", "")
    assert "e164" in stdout
    json_code, json_out, _ = run_cli(
        "+1 202 555 0123", "--json", "--redact", "--no-banner"
    )
    assert json_code == EXIT_OK
    payload = json.loads(json_out)
    assert payload["formats"]["e164"] != "+12025550123"
    assert "X" in payload["formats"]["e164"]
    assert redact_number("+12025550123") == payload["formats"]["e164"]


def test_csv_redact_with_fields() -> None:
    code, stdout, _ = run_cli(
        "+1 202 555 0123",
        "--format",
        "csv",
        "--fields",
        "e164,region",
        "--redact",
        "--no-banner",
    )
    assert code == EXIT_OK
    rows = list(csv.DictReader(io.StringIO(stdout)))
    assert rows[0]["region"] == "US"
    assert rows[0]["e164"] != "+12025550123"
    assert "X" in rows[0]["e164"]


def test_config_default_region(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "config.toml"
    config.write_text("region = \"GB\"\nformat = \"text\"\nbanner = false\n", encoding="utf-8")
    monkeypatch.delenv("PHONE_METADATA_NO_CONFIG", raising=False)
    monkeypatch.setenv("PHONE_METADATA_CONFIG", str(config))
    code, stdout, _ = run_cli("020 7946 0018")
    assert code == EXIT_OK
    assert "+44" in stdout
    assert "GB" in stdout


def test_no_config_ignores_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "config.toml"
    config.write_text("region = \"GB\"\n", encoding="utf-8")
    monkeypatch.delenv("PHONE_METADATA_NO_CONFIG", raising=False)
    monkeypatch.setenv("PHONE_METADATA_CONFIG", str(config))
    code, _stdout, stderr = run_cli("020 7946 0018", "--no-config", "--no-banner")
    assert code == EXIT_MISSING_REGION
    assert "--region" in stderr


def test_config_rejects_phone_numbers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = tmp_path / "config.toml"
    config.write_text("number = \"+12025550123\"\n", encoding="utf-8")
    monkeypatch.delenv("PHONE_METADATA_NO_CONFIG", raising=False)
    monkeypatch.setenv("PHONE_METADATA_CONFIG", str(config))
    code, _stdout, stderr = run_cli("+1 202 555 0123", "--no-banner")
    assert code == EXIT_USAGE
    assert "phone numbers" in stderr.lower()


def test_env_lang_translates_text_not_json_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PHONE_METADATA_LANG", "es")
    code, stdout, _ = run_cli("+1 202 555 0123", "--no-banner")
    assert code == EXIT_OK
    assert "plan de numeración" in stdout.lower() or "Metadatos" in stdout
    json_code, json_out, _ = run_cli("+1 202 555 0123", "--json", "--no-banner")
    assert json_code == EXIT_OK
    payload = json.loads(json_out)
    assert "formats" in payload
    assert "numbering_plan" in payload
    assert payload["numbering_plan"]["region"] == "US"


def test_json_keys_stable_with_lang_flag() -> None:
    code, stdout, _ = run_cli("+1 202 555 0123", "--json", "--lang", "es", "--no-banner")
    assert code == EXIT_OK
    payload = json.loads(stdout)
    assert payload["ok"] is True
    assert "e164" in payload["formats"]


def test_man_page_and_packaging_files_exist() -> None:
    man = REPO / "man" / "phone-metadata.1"
    makefile = REPO / "Makefile"
    deb = REPO / "packaging" / "build-deb.sh"
    control = REPO / "packaging" / "control"
    assert man.is_file()
    text = man.read_text(encoding="utf-8")
    assert "PHONE-METADATA" in text
    assert "offline" in text.lower()
    assert makefile.is_file()
    assert "deb" in makefile.read_text(encoding="utf-8")
    assert deb.is_file()
    assert control.is_file()
