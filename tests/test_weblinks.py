"""Search links are formatted locally and never fetched."""

from __future__ import annotations

import json

import phone_metadata.browser_launch as browser_launch
from phone_metadata.constants import EXIT_OK, EXIT_USAGE
from phone_metadata.weblinks import (
    PRIVACY_WARNING,
    build_search_links,
    quote_query,
)
from tests.conftest import run_cli

US_FICTIONAL = "+1 202 555 0123"
US_E164 = "+12025550123"


def test_quote_query_without_urllib() -> None:
    assert " " not in quote_query('"+12025550123" spam')
    assert quote_query("a b") == "a+b"
    assert quote_query("+") == "%2B"


def test_build_search_links_uses_public_urls_only() -> None:
    links = build_search_links(
        formats={"e164": US_E164, "international": "+1 202-555-0123", "entered": US_FICTIONAL},
        providers=("google", "bing", "duckduckgo"),
        categories=("spam",),
        query_formats=("e164",),
    )
    urls = [item.url for item in links]
    assert any(u.startswith("https://www.google.com/search?q=") for u in urls)
    assert any(u.startswith("https://www.bing.com/search?q=") for u in urls)
    assert any(u.startswith("https://duckduckgo.com/?q=") for u in urls)
    joined = " ".join(item.query.lower() for item in links)
    assert "who owns" not in joined
    assert "home address" not in joined
    assert "github.com/mrdineshpathro" not in joined
    assert "buymeacoffee" not in joined


def test_web_links_cli_formats_urls_and_does_not_open_browser(
    monkeypatch,
) -> None:
    opened: list[str] = []
    monkeypatch.setattr(browser_launch, "_opener", opened.append)
    code, stdout, stderr = run_cli(
        US_FICTIONAL,
        "--web-links",
        "--query-format",
        "e164",
        "--web-category",
        "spam",
        "--no-banner",
    )
    assert code == EXIT_OK
    assert "https://duckduckgo.com/?q=" in stdout
    assert "https://www.google.com/search?q=" in stdout
    assert "unverified" in stdout.lower() or "unverified" in stderr.lower()
    assert PRIVACY_WARNING.split(".")[0] in stderr
    assert opened == []
    assert "mrdineshpatro" not in stdout.lower()


def test_web_links_json_marks_not_fetched() -> None:
    code, stdout, _ = run_cli(
        US_FICTIONAL,
        "--web-links",
        "--json",
        "--query-format",
        "e164",
        "--web-provider",
        "duckduckgo",
        "--web-category",
        "spam",
        "--no-banner",
    )
    assert code == EXIT_OK
    payload = json.loads(stdout)
    assert payload["web_links"]["network_requested_by_this_tool"] is False
    assert payload["web_links"]["results_fetched"] is False
    assert payload["web_links"]["offline_generated"] is True
    assert payload["web_links"]["links"]
    assert payload["web_links"]["links"][0]["fetched"] is False


def test_batch_rejects_web_links() -> None:
    code, _stdout, stderr = run_cli(
        "--batch",
        "--web-links",
        "--no-banner",
        stdin_text=US_FICTIONAL + "\n",
    )
    assert code == EXIT_USAGE
    assert "batch" in stderr.lower()


def test_open_web_search_requires_confirmation(monkeypatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(browser_launch, "_opener", opened.append)
    code, _stdout, stderr = run_cli(
        US_FICTIONAL,
        "--open-web-search",
        "--web-provider",
        "duckduckgo",
        "--web-category",
        "government",
        "--query-format",
        "e164",
        "--no-banner",
    )
    assert code == EXIT_USAGE
    assert opened == []
    assert "Preview" in stderr or "preview" in stderr.lower()
    assert US_E164 in stderr or "12025550123" in stderr.replace(" ", "")


def test_open_web_search_with_confirm_uses_isolated_opener(monkeypatch) -> None:
    opened: list[str] = []
    monkeypatch.setattr(browser_launch, "_opener", opened.append)
    code, _stdout, stderr = run_cli(
        US_FICTIONAL,
        "--open-web-search",
        "--web-provider",
        "bing",
        "--web-category",
        "spam",
        "--query-format",
        "e164",
        "--confirm-web-search",
        "--no-banner",
    )
    assert code == EXIT_OK
    assert len(opened) == 1
    assert opened[0].startswith("https://www.bing.com/search?q=")
    assert "not offline" in stderr.lower() or "not offline" in PRIVACY_WARNING.lower()
    assert "unverified" in stderr.lower() or "spam" in stderr.lower()


def test_redact_warns_that_search_still_exposes_number() -> None:
    code, stdout, stderr = run_cli(
        US_FICTIONAL,
        "--web-links",
        "--redact",
        "--query-format",
        "e164",
        "--web-provider",
        "google",
            "--web-category",
            "spam",
            "--no-banner",
    )
    assert code == EXIT_OK
    assert "cannot hide" in stderr.lower() or "unredacted" in stderr.lower()
    assert US_E164.replace("+", "") in stdout.replace("%2B", "+").replace("%20", "") or "12025550123" in stdout


def test_web_site_template_not_a_direct_result_page() -> None:
    links = build_search_links(
        formats={"e164": US_E164},
        providers=("duckduckgo",),
        categories=("government",),
        query_formats=("e164",),
        sites=("fcc.gov",),
    )
    site_links = [item for item in links if item.site == "fcc.gov"]
    assert site_links
    assert site_links[0].url.startswith("https://duckduckgo.com/?q=")
    assert "site:fcc.gov" in site_links[0].query
    assert not site_links[0].url.startswith("https://fcc.gov")


def test_blocked_reverse_lookup_domain() -> None:
    code, _stdout, stderr = run_cli(
        US_FICTIONAL,
        "--web-links",
        "--web-site",
        "truecaller.com",
        "--query-format",
        "e164",
        "--web-category",
        "spam",
        "--web-provider",
        "duckduckgo",
        "--no-banner",
    )
    assert code == EXIT_USAGE
    assert "reverse" in stderr.lower() or "not offered" in stderr.lower()
