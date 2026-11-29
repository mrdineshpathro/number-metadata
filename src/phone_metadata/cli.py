"""Command-line interface for phone-metadata.

Runtime behaviour is offline. Submitted numbers are printed as the requested
result only; they are not logged, cached, or written to temporary files.
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any, Optional, Sequence, TextIO

from phone_metadata import __version__
from phone_metadata.batch import (
    DEFAULT_MAX_ENTRIES,
    DEFAULT_MAX_LINE_LENGTH,
    process_batch,
    read_batch_lines,
)
from phone_metadata.catalog import (
    calling_code_info,
    list_supported_regions,
    parse_calling_code,
    region_info,
)
from phone_metadata.config import load_preferences
from phone_metadata.constants import (
    BANNER,
    CAVEATS,
    EPILOG,
    EXIT_INVALID_NUMBER,
    EXIT_OK,
    EXIT_UNEXPECTED,
    EXIT_USAGE,
    INDIA_CAVEATS,
    POSSIBLE_NOTE,
    TYPE_CATEGORY_NOTE,
    VALID_NOTE,
)
from phone_metadata.doctor import doctor_report
from phone_metadata.errors import MetadataError, UsageError
from phone_metadata.fields import AVAILABLE_FIELDS, DEFAULT_CSV_FIELDS, parse_fields
from phone_metadata.i18n import translate
from phone_metadata.lookup import (
    PARSING_CONTEXT_NOTE,
    InspectionResult,
    compare_numbers,
    inspect_number,
)
from phone_metadata.output import dump_csv, dump_json, dump_jsonl
from phone_metadata.redact import redact_message, redact_number
from phone_metadata.selftest import run_self_test
from phone_metadata.sanitize import display_digits, sanitize_for_display
from phone_metadata.shortcodes import SHORT_CAVEATS, ShortCodeResult, inspect_short_number
from phone_metadata.weblinks import (
    CATEGORIES,
    PRIVACY_WARNING,
    PROVIDERS,
    QUERY_FORMATS,
    SearchLink,
    build_search_links,
    default_official_site_links,
    links_payload,
)

__all__ = ["main"]

_RESET = "\033[0m"
_BOLD = "\033[1m"
_DIM = "\033[2m"
_CYAN = "\033[36m"
_GREEN = "\033[32m"
_YELLOW = "\033[33m"
_RED = "\033[31m"

def main(
    argv: Optional[Sequence[str]] = None,
    stdout: Optional[TextIO] = None,
    stderr: Optional[TextIO] = None,
    stdin: Optional[TextIO] = None,
) -> int:
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    inn = stdin if stdin is not None else sys.stdin
    old_out, old_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = out, err
    try:
        return _run(argv, out, err, inn)
    finally:
        sys.stdout, sys.stderr = old_out, old_err


def _run(argv: Optional[Sequence[str]], out: TextIO, err: TextIO, inn: TextIO) -> int:
    argv_list = list(sys.argv[1:] if argv is None else argv)
    try:
        prefs = load_preferences(disabled=_no_config_requested(argv_list))
        args = _parse_args(argv_list, err)
        _apply_preferences(args, prefs, argv_list)
    except UsageError as exc:
        _print_error(err, exc.message, lang="en", color_pref="auto")
        return exc.exit_code
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return EXIT_OK
        if isinstance(code, int):
            return code
        return EXIT_USAGE

    lang = args.lang or "en"
    if args.plain:
        args.color = "never"
    if not args.no_banner:
        _print_banner(err, args.color, plain=args.plain)

    try:
        return _dispatch(args, out, err, inn, lang)
    except MetadataError as exc:
        return _emit_error(
            exc, args.format, out, err, lang, args.color, redact=args.redact
        )
    except Exception:
        fallback = MetadataError(
            "An unexpected error occurred while reading local numbering-plan "
            "metadata. No network lookup was attempted."
        )
        fallback.exit_code = EXIT_UNEXPECTED
        fallback.error_code = "unexpected"
        return _emit_error(
            fallback, args.format, out, err, lang, args.color, redact=args.redact
        )


def _dispatch(
    args: argparse.Namespace,
    out: TextIO,
    err: TextIO,
    inn: TextIO,
    lang: str,
) -> int:
    if args.self_test:
        return _cmd_self_test(args, out)
    if args.explain:
        return _cmd_explain(args, out)
    if args.doctor:
        return _cmd_doctor(args, out, lang)
    if args.list_regions:
        return _cmd_list_regions(args, out, lang)
    if args.calling_code_info is not None:
        return _cmd_calling_code(args, out, lang)
    if args.region_info is not None:
        return _cmd_region_info(args, out, lang)
    if args.compare:
        result = compare_numbers(
            args.compare[0],
            args.compare[1],
            args.region,
            strict_e164=args.strict_e164,
        )
        return _cmd_compare(result, args, out, lang)
    if args.interactive or args.stdin:
        if args.number:
            raise UsageError("Do not pass a number argument with --interactive or --stdin.")
        if args.batch:
            raise UsageError("--interactive/--stdin cannot be combined with --batch.")
        if args.interactive:
            args.number = _read_hidden(err)
        else:
            line = inn.readline()
            if not line or not line.strip():
                raise UsageError("No phone number was provided on stdin.")
            args.number = line.strip()
    if args.batch:
        if args.web_links or args.open_web_search:
            raise UsageError(
                "Web search links are disabled for --batch so numbers are not "
                "bulk-searched by accident. Use one number at a time."
            )
        return _cmd_batch(args, out, inn, lang)
    if not args.number:
        raise UsageError(
            "Provide a phone number, or use --list-regions, "
            "--calling-code-info, --region-info, --compare, --batch-stdin, "
            "--interactive, --stdin, --doctor, --self-test, or --explain."
        )
    if args.find_duplicates:
        raise UsageError("--find-duplicates requires --batch.")
    if args.short:
        result = inspect_short_number(args.number, args.region)
        web_bundle = _prepare_web_bundle(args, result, None)
        _emit_short(result, args, out, lang, web_bundle=web_bundle)
        web_code = _finish_web_search(args, out, err, inn, web_bundle)
        if args.check and not result.valid:
            return EXIT_INVALID_NUMBER
        return web_code
    result = inspect_number(
        args.number, args.region, strict_e164=args.strict_e164
    )
    web_bundle = _prepare_web_bundle(args, None, result)
    _emit_number(result, args, out, lang, web_bundle=web_bundle)
    web_code = _finish_web_search(args, out, err, inn, web_bundle)
    if args.check and not result.valid:
        return EXIT_INVALID_NUMBER
    return web_code


def _parse_args(
    argv: Optional[Sequence[str]],
    err: TextIO,
) -> argparse.Namespace:
    parser = _Parser(
        prog="phone-metadata",
        description=(
            "Report offline numbering-plan metadata for a phone number using "
            "the local phonenumbers dataset. This is not a live lookup and "
            "does not identify the person using a number."
        ),
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        stream=err,
    )
    parser.add_argument(
        "number",
        nargs="?",
        default=None,
        help=(
            "Phone number. International input must begin with +. "
            "National-format input requires --region unless a default region "
            "is set in config/environment. The region is never guessed."
        ),
    )
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(
        "--list-regions",
        action="store_true",
        help="List ISO regions and calling codes from local metadata.",
    )
    modes.add_argument(
        "--calling-code-info",
        metavar="CODE",
        help="Show numbering-plan regions that use a calling code (example: 1).",
    )
    modes.add_argument(
        "--region-info",
        metavar="REGION",
        help="Show local numbering-plan profile for an ISO region (example: GB).",
    )
    modes.add_argument(
        "--doctor",
        action="store_true",
        help="Print local environment diagnostics (no phone number, no network).",
    )
    modes.add_argument(
        "--compare",
        nargs=2,
        metavar=("A", "B"),
        help="Compare two inputs after local E.164 normalization. Does not save either number.",
    )
    parser.add_argument(
        "--batch",
        action="store_true",
        help="Read numbers from stdin (one per line). Nothing is written to disk.",
    )
    parser.add_argument(
        "--batch-stdin",
        action="store_true",
        help="Alias for --batch: newline-separated numbers on stdin (no temp files).",
    )
    parser.add_argument(
        "--stdin",
        action="store_true",
        help="Read a single number from stdin (no temp files).",
    )
    parser.add_argument(
        "--interactive",
        action="store_true",
        help=(
            "Prompt for a hidden number (not shown as you type). Hidden input "
            "does not protect against every form of monitoring. Prefer this "
            "over argv if you want to avoid shell history."
        ),
    )
    parser.add_argument(
        "--self-test",
        action="store_true",
        help="Run built-in local checks with synthetic numbers. No network.",
    )
    parser.add_argument(
        "--explain",
        action="store_true",
        help="Explain possible vs valid, privacy limits, and input recommendations.",
    )
    parser.add_argument(
        "--region",
        metavar="ISO",
        default=None,
        help=(
            "ISO 3166-1 alpha-2 numbering-plan region for national-format "
            "or short-code input (example: IN or GB). Required for national "
            "input; never guessed. --region IN is parsing context, not location."
        ),
    )
    parser.add_argument(
        "--short",
        action="store_true",
        help=(
            "Analyze the input as a short code using local short-number "
            "metadata. Requires --region. Never treats a match as a reason to call."
        ),
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Write JSON to stdout (equivalent to --format json).",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json", "jsonl", "csv", "markdown"),
        default=None,
        help="Output format: text, json, jsonl, csv, or markdown. Written only to stdout.",
    )
    parser.add_argument(
        "--fields",
        metavar="LIST",
        default=None,
        help=(
            "Comma-separated field names to include "
            "(example: type,region,valid). "
            f"Available: {', '.join(AVAILABLE_FIELDS)}."
        ),
    )
    parser.add_argument(
        "--redact",
        action="store_true",
        help="Mask subscriber digits in displayed numbers (text, JSON, and CSV).",
    )
    parser.add_argument(
        "--lang",
        "--language",
        metavar="CODE",
        default=None,
        help="Interface language for text labels (bundled en, es, or hi). JSON keys stay English.",
    )
    parser.add_argument(
        "--display-digits",
        choices=("ascii", "native"),
        default="ascii",
        help=(
            "Display-only digits in text output (ascii default, native=Devanagari). "
            "E.164, JSON, and comparison stay ASCII."
        ),
    )
    parser.add_argument(
        "--color",
        choices=("auto", "always", "never"),
        default=None,
        help="ANSI color for text output (default: auto).",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable ANSI color (same as --color never; also respects NO_COLOR).",
    )
    parser.add_argument(
        "--no-banner",
        action="store_true",
        help="Suppress the attribution banner on stderr.",
    )
    parser.add_argument(
        "--strict-e164",
        action="store_true",
        help=(
            "Accept only + followed by digits (no spaces or punctuation). "
            "Syntax and numbering-plan validity are reported separately."
        ),
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help=(
            "Exit 0 only when the number matches numbering-plan validity rules. "
            "Exit 1 for invalid numbering-plan input. Command errors stay 2-4."
        ),
    )
    parser.add_argument(
        "--find-duplicates",
        action="store_true",
        help="With --batch, report line numbers of duplicate normalized numbers.",
    )
    parser.add_argument(
        "--max-line-length",
        type=int,
        default=None,
        metavar="N",
        help=f"Maximum batch line length (default {DEFAULT_MAX_LINE_LENGTH}). Over-length lines are skipped; processing continues.",
    )
    parser.add_argument(
        "--max-batch-entries",
        type=int,
        default=None,
        metavar="N",
        help=f"Maximum batch entries (default {DEFAULT_MAX_ENTRIES}). Processing stops when exceeded.",
    )
    parser.add_argument(
        "--plain",
        action="store_true",
        help="Plain, screen-reader-friendly text: no color, decorative symbols, or terminal controls.",
    )
    parser.add_argument(
        "--web-links",
        action="store_true",
        help=(
            "Print public Google/Bing/DuckDuckGo search URLs locally. "
            "Does not contact any website or open a browser."
        ),
    )
    parser.add_argument(
        "--open-web-search",
        action="store_true",
        help=(
            "After a preview and explicit confirmation, open ONE search URL in "
            "the default browser. Not offline. Requires --web-provider, "
            "--web-category, --query-format, and --confirm-web-search (or interactive YES)."
        ),
    )
    parser.add_argument(
        "--web-provider",
        metavar="NAME",
        default=None,
        help="Search provider: google, bing, or duckduckgo.",
    )
    parser.add_argument(
        "--web-category",
        metavar="NAME",
        default=None,
        help="Safe category: government or spam.",
    )
    parser.add_argument(
        "--query-format",
        metavar="NAME",
        default=None,
        help="Which number form to put in the query: entered, international, or e164. Not all variants.",
    )
    parser.add_argument(
        "--web-site",
        action="append",
        default=None,
        metavar="DOMAIN",
        help="Add a site:DOMAIN search-link template (not crawled, result pages not opened).",
    )
    parser.add_argument(
        "--confirm-web-search",
        action="store_true",
        help="Required non-interactive confirmation that you will share the query with the provider.",
    )
    parser.add_argument(
        "--no-config",
        action="store_true",
        help="Ignore the optional config file (environment variables still apply).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"phone-metadata {__version__}",
    )
    return parser.parse_args(argv)


def _apply_preferences(
    args: argparse.Namespace,
    prefs: Any,
    argv: Sequence[str],
) -> None:
    args.batch = bool(args.batch or args.batch_stdin)
    if args.no_color:
        args.color = "never"
    if args.format is None:
        args.format = prefs.format or "text"
    if args.json:
        explicit = _explicit_format(argv)
        if explicit and explicit != "json":
            raise UsageError("--json conflicts with --format; use only one.")
        args.format = "json"
    if args.color is None:
        args.color = prefs.color or "auto"
    if args.lang is None:
        args.lang = prefs.lang or "en"
    if not args.redact:
        args.redact = bool(prefs.redact)
    if not getattr(args, "plain", False):
        args.plain = bool(getattr(prefs, "plain", False))
    if args.max_line_length is None:
        args.max_line_length = prefs.max_line_length or DEFAULT_MAX_LINE_LENGTH
    if args.max_batch_entries is None:
        args.max_batch_entries = prefs.max_batch_entries or DEFAULT_MAX_ENTRIES
    if args.max_line_length <= 0 or args.max_batch_entries <= 0:
        raise UsageError("Batch limits must be greater than zero.")
    if not args.no_banner and prefs.banner is False:
        args.no_banner = True
    if args.region is None and prefs.region:
        number = (args.number or "").strip()
        if args.short or args.batch or (number and not number.startswith("+")):
            args.region = prefs.region
    catalog = (
        args.list_regions
        or args.calling_code_info
        or args.region_info
        or args.doctor
        or args.compare
        or args.self_test
        or args.explain
    )
    if catalog:
        if args.number:
            raise UsageError(
                "Do not pass a phone number together with catalog, --doctor, or --compare."
            )
        if args.short or args.batch:
            raise UsageError("Catalog/--doctor/--compare cannot be combined with --short or --batch.")
    if args.batch and args.number:
        raise UsageError("Do not pass a phone number with --batch; provide lines on stdin.")
    if (args.web_links or args.open_web_search) and catalog:
        raise UsageError("Web search options require a single phone number, not catalog mode.")


def _explicit_format(argv: Sequence[str]) -> Optional[str]:
    for index, item in enumerate(argv):
        if item == "--format" and index + 1 < len(argv):
            return argv[index + 1]
        if item.startswith("--format="):
            return item.split("=", 1)[1]
    return None


def _no_config_requested(argv: Sequence[str]) -> bool:
    return "--no-config" in argv


class _Parser(argparse.ArgumentParser):
    def __init__(self, *args: object, stream: TextIO, **kwargs: object) -> None:
        self._stream = stream
        super().__init__(*args, **kwargs)  # type: ignore[arg-type]

    def _print_message(self, message: str, file: Optional[TextIO] = None) -> None:
        super()._print_message(message, file or self._stream)

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(self._stream)
        self._stream.write(f"phone-metadata: error: {message}\n")
        raise UsageError(message)


def _use_color(stream: TextIO, preference: str) -> bool:
    if os.environ.get("NO_COLOR"):
        return False
    if preference == "never":
        return False
    if preference == "always":
        return True
    if os.environ.get("TERM") == "dumb":
        return False
    return bool(hasattr(stream, "isatty") and stream.isatty())


def _paint(text: str, code: str, enabled: bool) -> str:
    if not enabled:
        return text
    return f"{code}{text}{_RESET}"


def _print_banner(err: TextIO, color_pref: str, plain: bool = False) -> None:
    color = False if plain else _use_color(err, color_pref)
    lines = BANNER.splitlines()
    if not lines:
        return
    title = lines[0]
    if plain:
        title = title.replace("—", "-")
    err.write(_paint(title, _BOLD + _CYAN, color) + "\n")
    for line in lines[1:]:
        err.write(_paint(line, _DIM, color) + "\n")
    err.write("\n")


def _print_error(err: TextIO, message: str, lang: str, color_pref: str) -> None:
    color = _use_color(err, color_pref)
    prefix = translate("error_prefix", lang)
    err.write(_paint(prefix, _RED + _BOLD, color))
    err.write(f"{message}\n")


def _emit_error(
    exc: MetadataError,
    fmt: str,
    out: TextIO,
    err: TextIO,
    lang: str,
    color_pref: str,
    redact: bool = False,
) -> int:
    message = sanitize_for_display(exc.message)
    if redact:
        message = redact_message(message)
    payload = {
        "ok": False,
        "source": "local-numbering-plan-metadata",
        "live_lookup": False,
        "identifies_person": False,
        "error": {
            "code": exc.error_code,
            "message": message,
            "reason": getattr(exc, "reason", None),
        },
    }
    if fmt == "json":
        dump_json(payload, out)
    elif fmt == "jsonl":
        dump_jsonl(payload, out)
    elif fmt == "csv":
        dump_csv(
            [
                {
                    "ok": False,
                    "error_code": exc.error_code,
                    "error_message": message,
                    "reason": getattr(exc, "reason", None),
                }
            ],
            ("ok", "error_code", "error_message", "reason"),
            out,
        )
    else:
        _print_error(err, message, lang, color_pref)
    return exc.exit_code


def _t(key: str, lang: str) -> str:
    return translate(key, lang)


def _yes_no(value: bool, lang: str) -> str:
    return _t("yes", lang) if value else _t("no", lang)


def _human_type(value: str) -> str:
    return value.replace("_", " ")


def _na(lang: str) -> str:
    return _t("not_available", lang)


def _prepare_web_bundle(
    args: argparse.Namespace,
    short: Optional[ShortCodeResult],
    full: Optional[InspectionResult],
) -> Optional[dict[str, Any]]:
    if not args.web_links and not args.open_web_search:
        return None
    formats = _query_format_values(args.number, short, full)
    providers = _split_choice(args.web_provider, tuple(PROVIDERS))
    categories = _split_choice(args.web_category, tuple(CATEGORIES))
    qformats = _split_choice(args.query_format, QUERY_FORMATS)
    if args.open_web_search:
        if args.web_provider is None or args.web_category is None or args.query_format is None:
            raise UsageError(
                "--open-web-search opens one query only. Set --web-provider, "
                "--web-category, and --query-format each to a single value. "
                "Do not submit every variant automatically."
            )
        if len(providers) != 1 or len(categories) != 1 or len(qformats) != 1:
            raise UsageError(
                "--open-web-search opens one query only. Do not pass multiple "
                "providers, categories, or formats."
            )
    else:
        if args.query_format is None:
            qformats = ("international",) if formats.get("international") else ("entered",)
        if args.web_provider is None:
            providers = tuple(PROVIDERS)
        if args.web_category is None:
            categories = tuple(CATEGORIES)
    links = build_search_links(
        formats=formats,
        providers=providers,
        categories=categories,
        query_formats=qformats,
        sites=args.web_site,
    )
    extras: list[SearchLink] = []
    if args.web_links and not args.web_site:
        seed = formats.get("international") or formats.get("e164") or formats.get("entered")
        if seed:
            extras = default_official_site_links(seed)
    return {
        "links": links,
        "extras": extras,
        "payload": links_payload(
            list(links) + list(extras),
            browser_open_requested=bool(args.open_web_search),
        ),
    }


def _finish_web_search(
    args: argparse.Namespace,
    out: TextIO,
    err: TextIO,
    inn: TextIO,
    bundle: Optional[dict[str, Any]],
) -> int:
    if bundle is None:
        return EXIT_OK
    if args.format != "json":
        _emit_web_links(args, out, err, bundle["links"], bundle["extras"])
    else:
        err.write(sanitize_for_display(PRIVACY_WARNING) + "\n")
        if args.redact:
            err.write(
                "Note: --redact hides digits in the numbering-plan report, but "
                "search URLs still contain the unredacted query.\n"
            )
    if args.open_web_search:
        links = bundle["links"]
        return _open_confirmed_search(args, err, inn, links[0] if links else None)
    return EXIT_OK


def _split_choice(raw: Optional[str], allowed: Sequence[str]) -> tuple[str, ...]:
    if raw is None:
        return tuple(allowed)
    parts = tuple(item.strip().lower() for item in raw.split(",") if item.strip())
    if not parts:
        raise UsageError("Empty provider/category/format value.")
    return parts


def _query_format_values(
    entered: Optional[str],
    short: Optional[ShortCodeResult],
    full: Optional[InspectionResult],
) -> dict[str, str]:
    values: dict[str, str] = {}
    if entered and entered.strip():
        values["entered"] = entered.strip()
    if full is not None:
        values["international"] = full.international
        values["e164"] = full.e164
    if short is not None:
        values["entered"] = values.get("entered") or short.national_number
        values["international"] = short.national_number
        values["e164"] = short.national_number
    return values


def _emit_web_links(
    args: argparse.Namespace,
    out: TextIO,
    err: TextIO,
    links: Sequence[SearchLink],
    extras: Sequence[SearchLink],
) -> None:
    err.write(sanitize_for_display(PRIVACY_WARNING) + "\n\n")
    if args.redact:
        err.write(
            "Note: --redact hides digits in the numbering-plan report, but "
            "search URLs below still contain the unredacted query. A search "
            "provider would see the real number.\n\n"
        )
    payload = links_payload(list(links) + list(extras), browser_open_requested=False)
    if args.format == "json":
        dump_json({"web_links": payload}, out)
        return
    if args.format == "csv":
        dump_csv(
            [
                {
                    "provider": item.provider,
                    "category": item.category,
                    "query_format": item.query_format,
                    "url": item.url,
                    "site": item.site or "",
                }
                for item in list(links) + list(extras)
            ],
            ("provider", "category", "query_format", "url", "site"),
            out,
        )
        return
    lines = [
        "Optional public search links (generated locally; not fetched)",
        "The user chooses whether to open them. This tool does not scrape results.",
        "",
    ]
    for item in links:
        lines.append(f"{item.provider} / {item.category} / {item.query_format}")
        lines.append(f"  query: {sanitize_for_display(item.query)}")
        lines.append(f"  url:   {item.url}")
        lines.append(f"  note:  {item.note}")
        lines.append("")
    if extras:
        lines.append("Official public-source templates (site: search; not crawled, not opened):")
        for item in extras:
            lines.append(f"  {item.site}: {item.url}")
        lines.append("")
    out.write("\n".join(lines))


def _open_confirmed_search(
    args: argparse.Namespace,
    err: TextIO,
    inn: TextIO,
    link: Optional[SearchLink],
) -> int:
    if link is None:
        raise UsageError("No search URL could be built for --open-web-search.")
    err.write("Preview of the exact search query that would be shared:\n")
    err.write(f"  provider: {link.provider}\n")
    err.write(f"  category: {link.category}\n")
    err.write(f"  format:   {link.query_format}\n")
    err.write(f"  query:    {sanitize_for_display(link.query)}\n")
    err.write(f"  url:      {link.url}\n")
    err.write(
        "This is not offline. Confirm that you want to share this number with "
        f"{link.provider}. Type YES, or pass --confirm-web-search.\n"
    )
    confirmed = bool(args.confirm_web_search)
    if not confirmed and hasattr(inn, "isatty") and inn.isatty():
        err.write("Type YES to open this search: ")
        err.flush()
        answer = inn.readline()
        confirmed = (answer or "").strip() == "YES"
    if not confirmed:
        raise UsageError(
            "Search not opened. Re-run with --confirm-web-search after reviewing "
            "the preview, or type YES at the prompt."
        )
    # Isolated, lazy import: never used by --web-links or default offline mode.
    from phone_metadata.browser_launch import open_in_browser

    open_in_browser(link.url)
    err.write(
        "Opened the default browser with one search URL. This program did not "
        "fetch, parse, or store results. Browser history may retain the query.\n"
    )
    return EXIT_OK


def _cmd_doctor(args: argparse.Namespace, out: TextIO, lang: str) -> int:
    del lang
    report = doctor_report()
    if args.format == "json":
        dump_json(report, out)
        return EXIT_OK
    if args.format == "csv":
        dump_csv(
            [
                {
                    "python": report["python"]["version"],
                    "phone_metadata": report["phone_metadata"]["version"],
                    "phonenumbers": report["phonenumbers"]["version"],
                    "supported_regions": report["phonenumbers"]["supported_regions"],
                    "local_metadata": report["phonenumbers"]["local_metadata"],
                    "virtualenv": report["runtime"]["virtualenv"],
                    "network": False,
                }
            ],
            (
                "python",
                "phone_metadata",
                "phonenumbers",
                "supported_regions",
                "local_metadata",
                "virtualenv",
                "network",
            ),
            out,
        )
        return EXIT_OK
    lines = [
        "phone-metadata doctor (local only, no network)",
        f"  Python:           {report['python']['version']} ({report['python']['implementation']})",
        f"  phone-metadata:   {report['phone_metadata']['version']}",
        f"  phonenumbers:     {report['phonenumbers']['version']}",
        f"  Supported regions:{report['phonenumbers']['supported_regions']}",
        f"  Short regions:    {report['phonenumbers']['supported_short_regions']}",
        f"  Local metadata:   {'yes' if report['phonenumbers']['local_metadata'] else 'no'}",
        f"  Virtualenv:       {'yes' if report['runtime']['virtualenv'] else 'no'}",
        "  Root required:    no",
        "  Network:          no",
        (
            f"  India IN/+91:     "
            f"{'yes' if report['india']['supported'] else 'no'} "
            f"(calling code {report['india']['calling_code']}; "
            f"short-number metadata "
            f"{'yes' if report['india']['short_number_metadata'] else 'no'})"
        ),
        f"  India note:       {report['india']['note']}",
        f"  {report['note']}",
        "",
    ]
    out.write("\n".join(lines))
    return EXIT_OK


def _cmd_compare(result: Any, args: argparse.Namespace, out: TextIO, lang: str) -> int:
    del lang
    if args.format == "json":
        dump_json(result.to_json_dict(), out)
        return EXIT_OK
    if args.format == "csv":
        dump_csv(
            [{"same_normalized": result.same_normalized}],
            ("same_normalized",),
            out,
        )
        return EXIT_OK
    answer = "yes" if result.same_normalized else "no"
    out.write(
        "Same normalized number: "
        + answer
        + "\nComparison uses local parsing only. Neither number is saved or looked up.\n"
    )
    if args.check and not result.same_normalized:
        return EXIT_INVALID_NUMBER
    return EXIT_OK


def _cmd_batch(
    args: argparse.Namespace, out: TextIO, inn: TextIO, lang: str
) -> int:
    del lang
    if hasattr(inn, "isatty") and inn.isatty():
        raise UsageError(
            "--batch reads one number per line from stdin. Pipe a file or redirect stdin."
        )
    rows, limit_message, stopped = read_batch_lines(
        inn,
        max_line_length=args.max_line_length,
        max_entries=args.max_batch_entries,
    )
    report = process_batch(
        rows,
        region=args.region,
        strict_e164=args.strict_e164,
        max_line_length=args.max_line_length,
        truncated=stopped,
        limit_message=limit_message,
        stopped=stopped,
    )
    if args.format == "json":
        dump_json(
            report.to_json_dict(
                redact=args.redact, find_duplicates=args.find_duplicates
            ),
            out,
        )
        return report.exit_code(check=args.check)
    if args.format == "jsonl":
        for item in report.lines:
            if item.ok:
                e164 = item.e164 or ""
                if args.redact:
                    e164 = redact_number(e164)
                dump_jsonl(
                    {
                        "ok": True,
                        "line": item.line_number,
                        "e164": e164,
                        "valid": item.valid,
                        "possible": item.possible,
                        "live_lookup": False,
                    },
                    out,
                )
            else:
                msg = sanitize_for_display(item.error_message or "error")
                if args.redact:
                    msg = redact_message(msg)
                dump_jsonl(
                    {
                        "ok": False,
                        "line": item.line_number,
                        "live_lookup": False,
                        "error": {
                            "code": item.error_code,
                            "message": msg,
                            "reason": item.error_reason,
                        },
                    },
                    out,
                )
        return report.exit_code(check=args.check)
    if args.format == "csv":
        csv_rows = []
        for item in report.lines:
            e164 = item.e164 or ""
            if args.redact and e164:
                e164 = redact_number(e164)
            csv_rows.append(
                {
                    "line": item.line_number,
                    "ok": item.ok,
                    "e164": e164,
                    "valid": item.valid,
                    "error_code": item.error_code,
                }
            )
        dump_csv(csv_rows, ("line", "ok", "e164", "valid", "error_code"), out)
        return report.exit_code(check=args.check)
    lines_out: list[str] = []
    for item in report.lines:
        if item.ok:
            shown = item.e164 or ""
            if args.redact:
                shown = redact_number(shown)
            shown = sanitize_for_display(shown)
            status = "valid" if item.valid else "invalid-plan"
            lines_out.append(f"{item.line_number}: {status} {shown}".rstrip())
        else:
            msg = sanitize_for_display(item.error_message or "error")
            if args.redact:
                msg = redact_message(msg)
            lines_out.append(f"{item.line_number}: error {msg}")
    if args.find_duplicates:
        groups = report.duplicate_groups()
        if not groups:
            lines_out.append("duplicates: none")
        else:
            lines_out.append("duplicates:")
            for group in groups:
                shown = group["e164"]
                if args.redact:
                    shown = redact_number(str(shown))
                shown = sanitize_for_display(str(shown))
                joined = ", ".join(str(n) for n in group["lines"])
                lines_out.append(f"  lines {joined}: {shown}")
    if report.limit_message:
        lines_out.append(sanitize_for_display(report.limit_message))
    lines_out.append("")
    out.write("\n".join(lines_out))
    return report.exit_code(check=args.check)


def _cmd_list_regions(args: argparse.Namespace, out: TextIO, lang: str) -> int:
    rows = [item.to_dict() for item in list_supported_regions()]
    allowed = ("region", "calling_code", "shared_calling_code")
    fields = parse_fields(args.fields, allowed=allowed) or list(allowed)
    if args.format == "json":
        dump_json(
            {
                "ok": True,
                "source": "local-numbering-plan-metadata",
                "live_lookup": False,
                "identifies_person": False,
                "note": (
                    "ISO region codes and calling codes from local metadata. "
                    "A calling code does not identify a caller location."
                ),
                "regions": [{key: row[key] for key in fields} for row in rows],
            },
            out,
        )
        return EXIT_OK
    if args.format == "csv":
        dump_csv(rows, fields, out)
        return EXIT_OK
    color = _use_color(out, args.color)
    lines = [
        _paint(_t("regions_heading", lang), _BOLD + _CYAN, color),
        _paint(_t("regions_note", lang), _DIM, color),
        "",
        f"{'ISO':<8}{'CODE':<10}{'SHARED'}",
    ]
    for row in rows:
        code = "" if row["calling_code"] is None else str(row["calling_code"])
        shared = "yes" if row["shared_calling_code"] else "no"
        if args.fields:
            parts = [_csv_preview(row.get(name)) for name in fields]
            lines.append(" ".join(parts))
        else:
            lines.append(f"{row['region']:<8}{code:<10}{shared}")
    lines.append("")
    out.write("\n".join(lines))
    return EXIT_OK


def _csv_preview(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _cmd_calling_code(args: argparse.Namespace, out: TextIO, lang: str) -> int:
    info = calling_code_info(parse_calling_code(args.calling_code_info))
    if args.format == "json":
        dump_json(info.to_json_dict(), out)
        return EXIT_OK
    if args.format == "csv":
        dump_csv(
            [
                {
                    "calling_code": info.calling_code,
                    "shared": info.shared,
                    "non_geographic": info.non_geographic,
                    "main_region": info.main_region,
                    "regions": list(info.regions),
                }
            ],
            ("calling_code", "shared", "non_geographic", "main_region", "regions"),
            out,
        )
        return EXIT_OK
    color = _use_color(out, args.color)
    lines = [
        _paint(_t("calling_code", lang) + f" +{info.calling_code}", _BOLD + _CYAN, color),
        f"  {_t('shared_flag', lang)}:         {_yes_no(info.shared, lang)}",
        f"  {_t('non_geographic', lang)}:  {_yes_no(info.non_geographic, lang)}",
        f"  {_t('main_region', lang)}: {info.main_region or _na(lang)}",
        f"  {_t('regions', lang)}:     {', '.join(info.regions)}",
        "",
        _paint(_t("calling_code_note", lang), _YELLOW, color),
        "",
    ]
    out.write("\n".join(lines))
    return EXIT_OK


def _cmd_region_info(args: argparse.Namespace, out: TextIO, lang: str) -> int:
    info = region_info(args.region_info)
    if args.format == "json":
        dump_json(info.to_json_dict(), out)
        return EXIT_OK
    if args.format == "csv":
        dump_csv(
            [
                {
                    "region": info.region,
                    "supported": info.supported,
                    "calling_code": info.calling_code,
                    "shared_calling_code": info.shared_calling_code,
                    "main_region_for_code": info.main_region_for_code,
                    "national_prefix": info.national_prefix,
                    "international_prefix": info.international_prefix,
                    "mobile_number_portable": info.mobile_number_portable,
                    "number_type_categories": list(info.number_type_categories),
                    "short_number_metadata": info.short_number_metadata,
                }
            ],
            (
                "region",
                "supported",
                "calling_code",
                "shared_calling_code",
                "main_region_for_code",
                "national_prefix",
                "international_prefix",
                "mobile_number_portable",
                "number_type_categories",
                "short_number_metadata",
            ),
            out,
        )
        return EXIT_OK
    color = _use_color(out, args.color)
    categories = ", ".join(info.number_type_categories) or _na(lang)
    sharing = ", ".join(info.regions_sharing_code) or _na(lang)
    lines = [
        _paint(_t("region_profile", lang), _BOLD + _CYAN, color),
        f"  {_t('region', lang)}:                 {info.region}",
        f"  {_t('supported', lang)}:              {_yes_no(info.supported, lang)}",
        f"  {_t('calling_code', lang)}:          "
        + (f"+{info.calling_code}" if info.calling_code else _na(lang)),
        f"  {_t('shared', lang)}: {_yes_no(info.shared_calling_code, lang)} ({sharing})",
        f"  {_t('main_region', lang)}: {info.main_region_for_code or _na(lang)}",
        f"  {_t('national_prefix', lang)}:       {info.national_prefix or _na(lang)}",
        f"  {_t('international_prefix', lang)}: {info.international_prefix or _na(lang)}",
        f"  {_t('mnp', lang)}: {_yes_no(bool(info.mobile_number_portable), lang)}",
        f"  {_t('categories', lang)}: {categories}",
        f"  {_t('short_metadata', lang)}: {_yes_no(info.short_number_metadata, lang)}",
        "",
        _paint(_t("type_note", lang) + ": " + TYPE_CATEGORY_NOTE, _DIM, color),
        _paint(_t("region_profile_note", lang), _YELLOW, color),
        "",
    ]
    out.write("\n".join(lines))
    return EXIT_OK


def _emit_number(
    result: InspectionResult,
    args: argparse.Namespace,
    out: TextIO,
    lang: str,
    web_bundle: Optional[dict[str, Any]] = None,
) -> None:
    fields = parse_fields(args.fields)
    values = result.field_map(redact=args.redact)
    if args.format in {"json", "jsonl"}:
        if fields is None:
            payload = result.to_json_dict()
            if args.redact:
                payload["formats"]["e164"] = redact_number(result.e164)
                payload["formats"]["international"] = redact_number(result.international)
                payload["formats"]["national"] = redact_number(result.national)
                if payload.get("extension"):
                    payload["extension"] = redact_number(str(payload["extension"]))
        else:
            payload = {
                "ok": True,
                "source": "local-numbering-plan-metadata",
                "live_lookup": False,
                "identifies_person": False,
            }
            payload.update({name: values[name] for name in fields})
        if web_bundle is not None:
            payload["web_links"] = web_bundle["payload"]
        if args.format == "jsonl":
            dump_jsonl(payload, out)
        else:
            dump_json(payload, out)
        return
    if args.format == "csv":
        chosen = fields or list(DEFAULT_CSV_FIELDS)
        dump_csv([values], chosen, out)
        return
    if args.format == "markdown":
        out.write(_format_markdown(result, args.redact, fields))
        return
    if fields is not None:
        color = False if args.plain else _use_color(out, args.color)
        out.write(_format_selected_text(values, fields, lang, color))
        return
    color = False if args.plain else _use_color(out, args.color)
    out.write(
        _format_text(
            result,
            color,
            lang,
            args.redact,
            plain=args.plain,
            display_mode=args.display_digits,
        )
    )


def _emit_short(
    result: ShortCodeResult,
    args: argparse.Namespace,
    out: TextIO,
    lang: str,
    web_bundle: Optional[dict[str, Any]] = None,
) -> None:
    national = (
        redact_number(result.national_number, keep_last=1)
        if args.redact
        else result.national_number
    )
    if args.format == "json":
        payload = result.to_json_dict(redacted_national=national if args.redact else None)
        if web_bundle is not None:
            payload["web_links"] = web_bundle["payload"]
        dump_json(payload, out)
        return
    if args.format == "csv":
        fields = parse_fields(args.fields) or [
            "region",
            "national",
            "possible",
            "valid",
            "type",
        ]
        values = result.field_map(redact=args.redact)
        dump_csv([values], fields, out)
        return
    color = _use_color(out, args.color)
    lines = [
        _paint(_t("short_heading", lang), _BOLD + _CYAN, color),
        _paint(_t("intended_use", lang), _DIM, color),
        "",
        f"  {_t('region', lang)}:              {result.region}",
        f"  {_t('short_national', lang)}: {national}",
        f"  {_t('short_possible', lang)}: {_color_flag(result.possible, color, lang)}",
        f"  {_t('short_valid', lang)}:    {_color_flag(result.valid, color, lang)}",
        f"  {_t('short_emergency', lang)}: {_yes_no(result.emergency, lang)}",
        f"  {_t('short_connects', lang)}: {_yes_no(result.connects_to_emergency, lang)}",
        f"  {_t('short_carrier', lang)}: {_yes_no(result.carrier_specific, lang)}",
        f"  {_t('short_sms', lang)}: {_yes_no(result.sms_service, lang)}",
        f"  {_t('short_cost', lang)}: {_human_type(result.expected_cost)}",
        "",
        _paint(_t("short_never_call", lang), _YELLOW + _BOLD, color),
        _paint(_t("caveats", lang), _BOLD + _YELLOW, color),
    ]
    for caveat in SHORT_CAVEATS:
        lines.append("  - " + caveat)
    lines.append("")
    out.write("\n".join(lines))


def _format_selected_text(
    values: dict[str, Any],
    fields: Sequence[str],
    lang: str,
    color: bool,
) -> str:
    lines = [_paint(_t("heading", lang), _BOLD + _CYAN, color)]
    for name in fields:
        value = values.get(name)
        if isinstance(value, bool):
            shown = _yes_no(value, lang)
        elif value is None or value == []:
            shown = _na(lang)
        elif isinstance(value, (list, tuple)):
            shown = ", ".join(str(item) for item in value) or _na(lang)
        else:
            shown = str(value)
        lines.append(f"  {name}: {shown}")
    lines.append("")
    return "\n".join(lines)


def _format_text(
    result: InspectionResult,
    color: bool,
    lang: str,
    redact: bool,
    plain: bool = False,
    display_mode: str = "ascii",
) -> str:
    heading_text = _t("heading", lang)
    if plain:
        heading_text = heading_text.replace("—", "-")
        color = False
    heading = _paint(heading_text, _BOLD + _CYAN, color)
    intended = _paint(_t("intended_use", lang), _DIM, color)
    e164 = redact_number(result.e164) if redact else result.e164
    international = (
        redact_number(result.international) if redact else result.international
    )
    national = redact_number(result.national) if redact else result.national
    e164 = sanitize_for_display(e164)
    international = display_digits(sanitize_for_display(international), display_mode)
    national = display_digits(sanitize_for_display(national), display_mode)
    region_shown = result.region or _na(lang)
    if result.region == "001":
        region_shown = "001 (non-geographic numbering plan; not a country)"
    lines = [
        heading,
        intended,
        "",
        _paint(_t("formats", lang), _BOLD, color),
        f"  {_t('e164', lang)}:          {e164}",
        f"  {_t('international', lang)}:  {international}",
        f"  {_t('national', lang)}:       {national}",
        "",
        _paint(_t("numbering_plan", lang), _BOLD, color),
        f"  {_t('country_code', lang)}:   +{result.country_code}",
        f"  {_t('region', lang)}:         {region_shown}",
        f"  Non-geographic:  {_yes_no(result.non_geographic, lang)}",
        f"  {_t('possible', lang)}:       {_color_flag(result.possible, color, lang)}",
        f"  Possible reason: {result.possible_reason or '(not classified by the library)'}",
        f"  {_t('valid_plan', lang)}:   {_color_flag(result.valid, color, lang)}",
        f"  Invalid reason:  {result.invalid_reason or '(library did not provide a more specific reason)' if not result.valid else '(not applicable)'}",
        f"  E.164 syntax:    {_yes_no(result.e164_syntax, lang)}",
        f"  {_t('type', lang)}:           {_human_type(result.number_type)}",
        f"  {_t('type_note', lang)}:      {TYPE_CATEGORY_NOTE}",
        (
            f"  Extension:       {redact_number(result.extension) if redact and result.extension else (result.extension or _na(lang))}"
        ),
        f"  Possible means:  {POSSIBLE_NOTE}",
        f"  Valid means:     {VALID_NOTE}",
        f"  Dataset:         phonenumbers {result.dataset_version} (local metadata)",
    ]
    if result.provided_as == "national":
        lines.extend(
            [
                f"  Parsing context: --region {result.region_option}",
                f"                   {PARSING_CONTEXT_NOTE}",
            ]
        )
    lines.extend(
        [
            "",
            _paint(_t("geography", lang), _BOLD, color),
            (
                f"  {_t('description', lang)}:    "
                f"{sanitize_for_display(result.geography_description) or _na(lang)}"
            ),
            f"  {_t('time_zones', lang)}:     {_format_zones(result.time_zones, lang)}",
            "",
            _paint(_t("carrier", lang), _BOLD, color),
            (
                f"  {_t('label', lang)}:          "
                f"{sanitize_for_display(result.carrier_label) or _na(lang)}"
            ),
            "",
            _paint(_t("caveats", lang), _BOLD + _YELLOW, color),
        ]
    )
    for caveat in CAVEATS:
        lines.append("  - " + caveat)
    if result.region == "IN" or result.region_option == "IN":
        for caveat in INDIA_CAVEATS:
            lines.append("  - " + caveat)
    lines.append(
        "  - E.164 formatting or syntax does not prove that a number is assigned or active."
    )
    if result.non_geographic:
        lines.append(
            "  - Non-geographic numbering plans are not a country or a caller's location."
        )
    lines.append("")
    return "\n".join(lines)


def _color_flag(value: bool, color: bool, lang: str = "en") -> str:
    label = _yes_no(value, lang)
    if not color:
        return label
    return _paint(label, _GREEN if value else _YELLOW, True)


def _format_zones(zones: Sequence[str], lang: str) -> str:
    if not zones:
        return _na(lang)
    return ", ".join(zones)


def _format_markdown(
    result: InspectionResult,
    redact: bool,
    fields: Optional[Sequence[str]],
) -> str:
    values = result.field_map(redact=redact)
    chosen = list(fields) if fields else [
        "e164",
        "international",
        "national",
        "country_code",
        "region",
        "possible",
        "valid",
        "type",
        "extension",
        "carrier",
    ]
    lines = [
        "# Numbering-plan metadata",
        "",
        "Local offline metadata. Not a live lookup. Does not identify a person.",
        "",
        "| Field | Value |",
        "| --- | --- |",
    ]
    for name in chosen:
        value = values.get(name)
        if value is None or value == []:
            shown = "unknown"
        elif isinstance(value, bool):
            shown = "yes" if value else "no"
        elif isinstance(value, (list, tuple)):
            shown = ", ".join(str(item) for item in value) or "unknown"
        else:
            shown = str(value).replace("|", "\\|")
        lines.append(f"| {name} | {shown} |")
    lines.extend(
        [
            "",
            POSSIBLE_NOTE,
            "",
            VALID_NOTE,
            "",
            f"Dataset: phonenumbers {result.dataset_version} (local).",
            "",
        ]
    )
    return "\n".join(lines)


def _read_hidden(err: TextIO) -> str:
    import getpass

    err.write(
        "Interactive input is hidden in the terminal, but that does not protect "
        "against every form of monitoring (keyloggers, process tracers, etc.).\n"
        "Command-line arguments can appear in shell history and process listings; "
        "this prompt avoids putting the number on argv.\n"
    )
    err.flush()
    try:
        value = getpass.getpass("Number (hidden): ", stream=err)
    except Exception:
        value = getpass.getpass("Number (hidden): ")
    if not value or not str(value).strip():
        raise UsageError("No phone number was provided.")
    return str(value).strip()


def _cmd_self_test(args: argparse.Namespace, out: TextIO) -> int:
    report = run_self_test()
    if args.format in {"json", "jsonl"}:
        if args.format == "jsonl":
            dump_jsonl(report, out)
        else:
            dump_json(report, out)
        return EXIT_OK if report["ok"] else EXIT_UNEXPECTED
    lines = ["phone-metadata self-test (local, synthetic numbers only)", ""]
    for item in report["checks"]:
        mark = "ok" if item["ok"] else "FAIL"
        lines.append(f"  {mark}: {item['name']} - {item['detail']}")
    lines.append("")
    lines.append("Result: " + ("all checks passed" if report["ok"] else "one or more checks failed"))
    lines.append(f"phonenumbers {report['phonenumbers']}; network: no")
    lines.append("")
    out.write("\n".join(lines))
    return EXIT_OK if report["ok"] else EXIT_UNEXPECTED


def _cmd_explain(args: argparse.Namespace, out: TextIO) -> int:
    text = "\n".join(
        [
            "phone-metadata explains numbering-plan metadata, not live status.",
            "",
            POSSIBLE_NOTE,
            "",
            VALID_NOTE,
            "",
            "National-format input requires --region. That region is parsing context, not an owner's location.",
            "Numbers on the command line may appear in shell history or process listings. Use --interactive or --stdin when that matters.",
            "Hidden interactive input does not protect against every form of monitoring.",
            "--redact masks digits in this tool's output. It cannot hide a number from a search provider if you open a generated web link.",
            "The core tool never contacts the network. --web-links only prints URLs. --open-web-search requires confirmation and is not offline.",
            "Do not use this tool to identify people, owners, addresses, accounts, or live location.",
            "",
            "India (IN / +91): international input or national input with --region IN. The region is never guessed.",
            "Indian mobile number portability means a prefix does not identify the current carrier, telecom circle, or a person's location.",
            "Unicode decimal digits (including Devanagari) are normalized for parsing; E.164 stays ASCII.",
            "",
        ]
    )
    if args.format in {"json", "jsonl"}:
        payload = {
            "ok": True,
            "possible_note": POSSIBLE_NOTE,
            "valid_note": VALID_NOTE,
            "live_lookup": False,
        }
        if args.format == "jsonl":
            dump_jsonl(payload, out)
        else:
            dump_json(payload, out)
        return EXIT_OK
    out.write(text)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
