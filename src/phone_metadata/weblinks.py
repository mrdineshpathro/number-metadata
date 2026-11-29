"""Build public search URLs locally. No HTTP, DNS, APIs, or scraping.

Default analysis stays offline. These helpers only format https URLs for
ordinary search pages. They never fetch results or add attribution links
to a query.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Optional, Sequence

from phone_metadata.errors import UsageError
from phone_metadata.schema import SCHEMA_VERSION

__all__ = [
    "CATEGORIES",
    "OFFICIAL_SITE_TEMPLATES",
    "PRIVACY_WARNING",
    "PROVIDERS",
    "QUERY_FORMATS",
    "SearchLink",
    "blocked_site_reason",
    "build_search_links",
    "quote_query",
]

PROVIDERS: dict[str, tuple[str, str]] = {
    "duckduckgo": ("DuckDuckGo", "https://duckduckgo.com/?q="),
    "google": ("Google", "https://www.google.com/search?q="),
    "bing": ("Bing", "https://www.bing.com/search?q="),
}

QUERY_FORMATS = ("entered", "international", "e164")

CATEGORIES: dict[str, dict[str, str]] = {
    "government": {
        "label": "Official government, telecom-regulator, or consumer-protection notices",
        "template": (
            '"{query}" (FCC OR Ofcom OR "consumer protection" OR regulator '
            'OR "do not call" OR "nuisance call")'
        ),
        "note": (
            "Search links aimed at public official notices. This tool does not "
            "crawl government sites or open result pages."
        ),
    },
    "spam": {
        "label": "Public spam or scam reports",
        "template": '"{query}" (spam OR scam OR "unwanted call" OR robocall) report',
        "note": (
            "Crowdsourced spam reports are unverified user claims. They are not "
            "proof that a number is fraudulent or belongs to a particular person."
        ),
    },
}

# Domain-restricted templates (site: on a public search URL). Never crawled.
OFFICIAL_SITE_TEMPLATES: dict[str, str] = {
    "fcc.gov": "US Federal Communications Commission public pages",
    "ftc.gov": "US Federal Trade Commission public pages",
    "ofcom.org.uk": "UK communications regulator public pages",
    "gov.uk": "UK government public pages",
}

# This tool does not offer reverse-person, leak, or social-account search.
_BLOCKED_SITES = frozenset(
    {
        "beenverified.com",
        "dehashed.com",
        "fastpeoplesearch.com",
        "haveibeenpwned.com",
        "intelx.io",
        "spokeo.com",
        "thatsthem.com",
        "truecaller.com",
        "whitepages.com",
    }
)

_FORBIDDEN_QUERY_SNIPPETS = (
    "who owns",
    "owner of",
    "home address",
    "facebook.com",
    "instagram.com",
    "leak",
    "haveibeenpwned",
    "exact location",
)

PRIVACY_WARNING = (
    "Opening a search is not offline. The search provider will receive the "
    "query, which may include the phone number, plus your IP address and "
    "browser information. --redact can hide a number in this tool's displayed "
    "output, but it cannot hide the number from a search provider when that "
    "number is included in a query. This program does not save numbers or "
    "queries; the browser history or the provider may still retain them. "
    "Attribution links are never added to search queries. Results are external "
    "and unverified: they do not confirm an owner, assignment, reachability, "
    "current carrier, or location. Automatic collection of search results "
    "would require a search API or page scraping, which this project does not use."
)


@dataclass(frozen=True)
class SearchLink:
    provider: str
    category: str
    query_format: str
    query: str
    url: str
    note: str
    site: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "provider": self.provider,
            "category": self.category,
            "query_format": self.query_format,
            "query": self.query,
            "url": self.url,
            "note": self.note,
            "site": self.site,
            "fetched": False,
        }


def quote_query(text: str) -> str:
    """Percent-encode a query for a public search URL without urllib."""
    chunks: list[str] = []
    for char in text:
        code = ord(char)
        if char == " ":
            chunks.append("+")
        elif (
            48 <= code <= 57
            or 65 <= code <= 90
            or 97 <= code <= 122
            or char in "-._~"
        ):
            chunks.append(char)
        else:
            for byte in char.encode("utf-8"):
                chunks.append(f"%{byte:02X}")
    return "".join(chunks)


def blocked_site_reason(domain: str) -> Optional[str]:
    host = domain.strip().lower().removeprefix("www.")
    if host in _BLOCKED_SITES:
        return (
            f"Domain {host} is not offered. This tool does not provide "
            "reverse-person lookup, leaked-data, or social-account search."
        )
    return None


def _validate_site(domain: str) -> str:
    host = domain.strip().lower()
    if host.startswith("http://") or host.startswith("https://") or "/" in host:
        raise UsageError(
            "Use a bare domain for --web-site (example: fcc.gov). "
            "Result pages are not opened or crawled."
        )
    if not host or any(char for char in host if not (char.isalnum() or char in ".-")):
        raise UsageError(f"Invalid --web-site domain {domain!r}.")
    if "." not in host:
        raise UsageError(" --web-site requires a full domain such as fcc.gov.")
    reason = blocked_site_reason(host)
    if reason:
        raise UsageError(reason)
    return host


def _fill_template(template: str, query: str) -> str:
    filled = template.replace("{query}", query)
    lower = filled.lower()
    for snippet in _FORBIDDEN_QUERY_SNIPPETS:
        if snippet in lower:
            raise UsageError(
                "Refusing to build a reverse-lookup, leak, or social-account query."
            )
    return filled


def build_search_links(
    *,
    formats: dict[str, str],
    providers: Sequence[str],
    categories: Sequence[str],
    query_formats: Sequence[str],
    sites: Sequence[str] | None = None,
) -> list[SearchLink]:
    """Return search URLs. Does not contact any host."""
    links: list[SearchLink] = []
    for fmt in query_formats:
        if fmt not in QUERY_FORMATS:
            raise UsageError(
                f"Unknown --query-format {fmt!r}. Choose: {', '.join(QUERY_FORMATS)}."
            )
        raw = formats.get(fmt)
        if not raw:
            continue
        for category in categories:
            if category not in CATEGORIES:
                raise UsageError(
                    f"Unknown --web-category {category!r}. "
                    f"Choose: {', '.join(sorted(CATEGORIES))}."
                )
            spec = CATEGORIES[category]
            query = _fill_template(spec["template"], raw)
            for provider in providers:
                if provider not in PROVIDERS:
                    raise UsageError(
                        f"Unknown --web-provider {provider!r}. "
                        f"Choose: {', '.join(PROVIDERS)}."
                    )
                _label, prefix = PROVIDERS[provider]
                del _label
                links.append(
                    SearchLink(
                        provider=provider,
                        category=category,
                        query_format=fmt,
                        query=query,
                        url=prefix + quote_query(query),
                        note=spec["note"],
                    )
                )
            for site in sites or ():
                host = _validate_site(site)
                site_query = f'{query} site:{host}'
                # Official-source templates use DuckDuckGo public search URLs only
                # so this tool never opens the target domain itself.
                ddg_prefix = PROVIDERS["duckduckgo"][1]
                links.append(
                    SearchLink(
                        provider="duckduckgo",
                        category=category,
                        query_format=fmt,
                        query=site_query,
                        url=ddg_prefix + quote_query(site_query),
                        note=(
                            OFFICIAL_SITE_TEMPLATES.get(host)
                            or f"Domain-restricted public search for {host}. "
                            "Not crawled; result pages are not opened."
                        ),
                        site=host,
                    )
                )
    return links


def default_official_site_links(query: str) -> list[SearchLink]:
    """Optional site: templates for well-known public regulators. Not opened."""
    links: list[SearchLink] = []
    prefix = PROVIDERS["duckduckgo"][1]
    for host, label in OFFICIAL_SITE_TEMPLATES.items():
        site_query = f'"{query}" site:{host}'
        links.append(
            SearchLink(
                provider="duckduckgo",
                category="government",
                query_format="international",
                query=site_query,
                url=prefix + quote_query(site_query),
                note=label + ". Template only; not crawled and not opened.",
                site=host,
            )
        )
    return links


def links_payload(
    links: Iterable[SearchLink],
    *,
    browser_open_requested: bool = False,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "offline_generated": True,
        "network_requested_by_this_tool": False,
        "browser_open_requested": browser_open_requested,
        "results_fetched": False,
        "warning": PRIVACY_WARNING,
        "links": [item.to_dict() for item in links],
    }
