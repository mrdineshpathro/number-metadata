"""CLI tests, including JSON isolation from the stderr banner."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from phone_metadata.cli import main
from phone_metadata.constants import (
    BANNER,
    EXIT_INVALID_NUMBER,
    EXIT_MISSING_REGION,
    EXIT_OK,
    EXIT_UNSUPPORTED_REGION,
    EXIT_USAGE,
)
from tests.conftest import run_cli

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"


def test_international_text_output() -> None:
    code, stdout, stderr = run_cli("+1 202 555 0123", "--no-banner")
    assert code == EXIT_OK
    assert "+12025550123" in stdout
    assert "Numbering-plan metadata" in stdout
    assert "not a live lookup" in stdout.lower()
    assert "does not identify" in stdout.lower() or "does not identify" in stderr.lower()
    assert "GitHub:" not in stdout
    assert stderr == ""


def test_national_with_region_text_output() -> None:
    code, stdout, _stderr = run_cli("020 7946 0018", "--region", "GB", "--no-banner")
    assert code == EXIT_OK
    assert "+44" in stdout
    assert "GB" in stdout


def test_national_without_region_exits_nonzero() -> None:
    code, stdout, stderr = run_cli("020 7946 0018", "--no-banner")
    assert code == EXIT_MISSING_REGION
    assert stdout == ""
    assert "--region" in stderr
    assert "not guessed" in stderr.lower()


def test_invalid_input_exits_nonzero() -> None:
    code, stdout, stderr = run_cli("not-a-number", "--no-banner")
    assert code == EXIT_INVALID_NUMBER
    assert stdout == ""
    assert "could not be parsed" in stderr.lower()

    code, stdout, stderr = run_cli("+not-a-number", "--json", "--no-banner")
    assert code == EXIT_INVALID_NUMBER
    payload = json.loads(stdout)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "invalid_number"


def test_unsupported_region_exits_nonzero() -> None:
    code, _stdout, stderr = run_cli("020 7946 0018", "--region", "XX", "--no-banner")
    assert code == EXIT_UNSUPPORTED_REGION
    assert "not a supported" in stderr.lower() or "unsupported" in stderr.lower()


def test_json_output_structure() -> None:
    code, stdout, stderr = run_cli("+1 202 555 0123", "--json", "--no-banner")
    assert code == EXIT_OK
    assert stderr == ""
    payload = json.loads(stdout)
    assert payload["ok"] is True
    assert payload["live_lookup"] is False
    assert payload["identifies_person"] is False
    assert payload["formats"]["e164"] == "+12025550123"
    assert payload["numbering_plan"]["region"] == "US"
    assert payload["numbering_plan"]["country_code"] == 1
    assert isinstance(payload["numbering_plan"]["possible"], bool)
    assert isinstance(payload["numbering_plan"]["valid"], bool)
    assert payload["numbering_plan"]["number_type"]
    assert "time_zones" in payload["geography"]
    assert "label" in payload["carrier"]
    assert payload["caveats"]
    assert stdout.strip().startswith("{")
    json.loads(stdout)  # entire stdout is parseable JSON


def test_json_error_for_missing_region() -> None:
    code, stdout, stderr = run_cli("020 7946 0018", "--json", "--no-banner")
    assert code == EXIT_MISSING_REGION
    assert stderr == ""
    payload = json.loads(stdout)
    assert payload["ok"] is False
    assert payload["error"]["code"] == "missing_region"


def test_banner_on_stderr_by_default() -> None:
    code, stdout, stderr = run_cli("+1 202 555 0123")
    assert code == EXIT_OK
    assert "phone-metadata — offline phone-number metadata" in stderr
    assert "https://github.com/mrdineshpathro" in stderr
    assert "https://www.instagram.com/mr_dineshpatro" in stderr
    assert "https://buymeacoffee.com/mrdineshpatro" in stderr
    assert "https://github.com/mrdineshpathro" not in stdout


def test_no_banner_flag_suppresses_attribution() -> None:
    code, _stdout, stderr = run_cli("+1 202 555 0123", "--no-banner")
    assert code == EXIT_OK
    assert stderr == ""
    assert "GitHub:" not in stderr


def test_banner_does_not_contaminate_json_stdout() -> None:
    """Banner is on stderr, so stdout remains parseable JSON."""
    code, stdout, stderr = run_cli("+1 202 555 0123", "--json")
    assert code == EXIT_OK
    assert "phone-metadata — offline phone-number metadata" in stderr
    for line in BANNER.splitlines():
        assert line in stderr
        assert line not in stdout
    payload = json.loads(stdout)
    assert payload["ok"] is True
    assert payload["formats"]["e164"] == "+12025550123"


def test_banner_does_not_contaminate_json_stdout_subprocess() -> None:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(SRC)
    env["NO_COLOR"] = "1"
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "phone_metadata",
            "+1 202 555 0123",
            "--json",
        ],
        check=False,
        capture_output=True,
        text=True,
        env=env,
        cwd=str(REPO_ROOT),
    )
    assert completed.returncode == EXIT_OK
    assert "GitHub:" in completed.stderr
    assert "GitHub:" not in completed.stdout
    payload = json.loads(completed.stdout)
    assert payload["ok"] is True


def test_help_epilog_contains_attribution_links() -> None:
    stdout = io.StringIO()
    stderr = io.StringIO()
    code = main(["--help"], stdout=stdout, stderr=stderr)
    assert code == EXIT_OK
    text = stdout.getvalue() + stderr.getvalue()
    assert "https://github.com/mrdineshpathro" in text
    assert "https://www.instagram.com/mr_dineshpatro" in text
    assert "https://buymeacoffee.com/mrdineshpatro" in text


def test_usage_error_when_number_missing() -> None:
    code, stdout, stderr = run_cli()
    assert code == EXIT_USAGE
    assert stdout == ""
    assert "error" in stderr.lower()


def test_no_color_is_respected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_COLOR", "1")
    stdout = io.StringIO()
    stderr = io.StringIO()
    # Pretend to be a TTY so color would otherwise be enabled.
    stdout.isatty = lambda: True  # type: ignore[method-assign]
    stderr.isatty = lambda: True  # type: ignore[method-assign]
    code = main(["+1 202 555 0123"], stdout=stdout, stderr=stderr)
    assert code == EXIT_OK
    assert "\033[" not in stdout.getvalue()
    assert "\033[" not in stderr.getvalue()
