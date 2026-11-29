"""Upgrade coverage: extensions, jsonl, markdown, stdin, interactive, self-test."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from phone_metadata.constants import EXIT_INVALID_NUMBER, EXIT_OK, EXIT_USAGE, POSSIBLE_NOTE, VALID_NOTE
from phone_metadata.lookup import inspect_number
from phone_metadata.redact import contains_full_number
from phone_metadata.schema import SCHEMA_VERSION
from tests.conftest import run_cli

US = "+1 202 555 0123"
US_E164 = "+12025550123"
GB = "020 7946 0018"


def test_extension_is_separate_from_e164() -> None:
    result = inspect_number("+1 202 555 0123 ext 99")
    assert result.e164 == US_E164
    assert result.extension == "99"
    payload = result.to_json_dict()
    assert payload["extension"] == "99"
    assert payload["formats"]["e164"] == US_E164
    assert payload["provenance"]["dataset"] == "phonenumbers"
    assert payload["provenance"]["network"] is False
    assert payload["schema_version"] == SCHEMA_VERSION
    assert payload["possible_note"]
    assert payload["valid_note"]


def test_jsonl_single_and_batch() -> None:
    code, stdout, stderr = run_cli(US, "--format", "jsonl", "--no-banner")
    assert code == EXIT_OK
    assert stderr == ""
    lines = [ln for ln in stdout.splitlines() if ln.strip()]
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["formats"]["e164"] == US_E164
    assert "\n  " not in lines[0]

    bcode, bout, _ = run_cli(
        "--batch-stdin",
        "--format",
        "jsonl",
        "--no-banner",
        stdin_text=f"{US}\nnot-a-number\n",
    )
    assert bcode == EXIT_OK
    objects = [json.loads(ln) for ln in bout.splitlines() if ln.strip()]
    assert objects[0]["ok"] is True
    assert objects[0]["line"] == 1
    assert objects[1]["ok"] is False
    assert objects[1]["line"] == 2


def test_markdown_output() -> None:
    code, stdout, _ = run_cli(US, "--format", "markdown", "--no-banner")
    assert code == EXIT_OK
    assert stdout.startswith("# Numbering-plan metadata")
    assert "| e164 |" in stdout
    assert US_E164 in stdout


def test_stdin_one_number() -> None:
    code, stdout, _ = run_cli("--stdin", "--no-banner", stdin_text=US + "\n")
    assert code == EXIT_OK
    assert US_E164 in stdout


def test_interactive_hidden_input(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("getpass.getpass", lambda prompt="", stream=None: US)
    code, stdout, stderr = run_cli("--interactive", "--no-banner")
    assert code == EXIT_OK
    assert US_E164 in stdout
    assert "does not protect against every form of monitoring" in stderr.lower() or "hidden" in stderr.lower()


def test_national_invalid_ambiguous_and_exit_codes() -> None:
    code, _, stderr = run_cli(GB, "--no-banner")
    assert code == EXIT_USAGE or code == 2
    assert "region" in stderr.lower()
    code_ok, _, _ = run_cli(GB, "--region", "GB", "--no-banner")
    assert code_ok == EXIT_OK
    code_bad, _, _ = run_cli("not-a-number", "--no-banner")
    assert code_bad == EXIT_INVALID_NUMBER
    code_uk, _, stderr_uk = run_cli(GB, "--region", "UK", "--no-banner")
    assert code_uk == 3
    assert "GB" in stderr_uk


def test_redact_never_includes_full_number() -> None:
    code, stdout, stderr = run_cli(US, "--redact", "--format", "json", "--no-banner")
    assert code == EXIT_OK
    assert not contains_full_number(stdout, US)
    assert not contains_full_number(stderr, US)
    assert US_E164 not in stdout


def test_fields_and_json_banner_split() -> None:
    code, stdout, stderr = run_cli(US, "--json", "--fields", "type,region,valid")
    assert code == EXIT_OK
    payload = json.loads(stdout)
    assert payload["region"] == "US"
    assert payload["valid"] is True
    assert "GitHub:" in stderr
    assert "GitHub:" not in stdout


def test_doctor_self_test_explain() -> None:
    dcode, dout, _ = run_cli("--doctor", "--json", "--no-banner")
    assert dcode == EXIT_OK
    doctor = json.loads(dout)
    assert doctor["phonenumbers"]["local_metadata"] is True
    assert doctor["network"] is False
    scode, sout, _ = run_cli("--self-test", "--no-banner")
    assert scode == EXIT_OK
    assert "us_drama_555" in sout
    assert "all checks passed" in sout
    ecode, eout, _ = run_cli("--explain", "--no-banner")
    assert ecode == EXIT_OK
    assert "Possible" in eout or POSSIBLE_NOTE.split()[0] in eout
    assert "shell history" in eout.lower()
    assert VALID_NOTE.split()[0] in eout or "Valid" in eout


def test_no_color_flag() -> None:
    code, stdout, _ = run_cli(US, "--no-color", "--no-banner")
    assert code == EXIT_OK
    assert "\033[" not in stdout


def test_privacy_no_files_written(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    code, _, _ = run_cli(US, "--no-banner")
    assert code == EXIT_OK
    leftover = [p for p in tmp_path.rglob("*") if p.is_file()]
    for path in leftover:
        text = path.read_text(encoding="utf-8", errors="ignore")
        assert US_E164 not in text
        assert "2025550123" not in text


def test_batch_limits_documented_behavior() -> None:
    stdin = f"{US}\n{'9' * 80}\n"
    code, stdout, _ = run_cli(
        "--batch-stdin",
        "--max-line-length",
        "40",
        "--format",
        "jsonl",
        "--no-banner",
        stdin_text=stdin,
    )
    assert code == EXIT_OK
    rows = [json.loads(ln) for ln in stdout.splitlines() if ln.strip()]
    assert rows[0]["ok"] is True
    assert rows[1]["ok"] is False
