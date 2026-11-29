"""Shared CLI helpers. Tests never write submitted numbers to disk."""

from __future__ import annotations

import io
import os
from typing import Sequence

import pytest

from phone_metadata.cli import main


@pytest.fixture(autouse=True)
def isolate_preferences(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep developer config/env from affecting tests."""
    for key in list(os.environ):
        if key.startswith("PHONE_METADATA_"):
            monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("PHONE_METADATA_NO_CONFIG", "1")


def run_cli(
    *argv: str,
    extra_env: dict[str, str] | None = None,
    stdin_text: str | None = None,
):
    """Run the CLI in-process with captured streams.

    ``extra_env`` is accepted for API symmetry with subprocess tests; callers
    that need environment changes should set ``os.environ`` around the call.
    """
    del extra_env
    stdout = io.StringIO()
    stderr = io.StringIO()
    stdin = io.StringIO(stdin_text or "")
    code = main(list(argv), stdout=stdout, stderr=stderr, stdin=stdin)
    return code, stdout.getvalue(), stderr.getvalue()


def argv(*parts: str) -> Sequence[str]:
    return parts
