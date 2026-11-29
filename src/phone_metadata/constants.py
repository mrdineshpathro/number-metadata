"""Shared strings, exit codes, and disclaimers.

This module is display-only. It never writes submitted numbers to disk.
"""

from __future__ import annotations

__all__ = [
    "BANNER",
    "CAVEATS",
    "EPILOG",
    "EXIT_INVALID_NUMBER",
    "EXIT_MISSING_REGION",
    "EXIT_OK",
    "EXIT_UNEXPECTED",
    "EXIT_UNSUPPORTED_REGION",
    "EXIT_USAGE",
    "INTENDED_USE",
    "LINKS",
    "SOURCE_LABEL",
    "TYPE_CATEGORY_NOTE",
    "POSSIBLE_NOTE",
    "VALID_NOTE",
    "UNKNOWN",
    "NOT_AVAILABLE",
    "INDIA_CAVEATS",
]

EXIT_OK = 0
EXIT_INVALID_NUMBER = 1
EXIT_MISSING_REGION = 2
EXIT_UNSUPPORTED_REGION = 3
EXIT_USAGE = 4
EXIT_UNEXPECTED = 4

SOURCE_LABEL = "local-numbering-plan-metadata"

LINKS = (
    "GitHub: https://github.com/mrdineshpathro",
    "Instagram: https://www.instagram.com/mr_dineshpatro",
    "Buy me a coffee: https://buymeacoffee.com/mrdineshpatro",
)

BANNER = "phone-metadata — offline phone-number metadata\n" + "\n".join(LINKS)

INTENDED_USE = (
    "Intended use: numbers you own or are authorized to check. "
    "This tool reports numbering-plan metadata from local data only. "
    "It does not identify a person, owner, address, account, or live location."
)

POSSIBLE_NOTE = (
    "Possible means the length and calling-code prefix could exist in the "
    "numbering plan. It does not mean the number is assigned, in use, or reachable."
)

VALID_NOTE = (
    "Valid means the number matches known numbering-plan rules in the local "
    "phonenumbers dataset. It does not mean the number is assigned, active, "
    "reachable, or currently located in the displayed region."
)

UNKNOWN = "unknown"
NOT_AVAILABLE = "not available in local metadata"

TYPE_CATEGORY_NOTE = (
    "A numbering-plan category such as toll-free, premium-rate, shared-cost, "
    "VoIP, pager, or personal-number does not establish a call's actual price, "
    "service, assignment, or reachability."
)

CAVEATS = (
    "This report is numbering-plan metadata from the local phonenumbers "
    "dataset. It is not a live lookup and does not identify a person.",
    "A valid-format number may be unassigned, disconnected, or spoofed.",
    "Carrier information may be missing or outdated, especially after number porting.",
    "A numbering region or time zone does not show a person's current location.",
    TYPE_CATEGORY_NOTE,
)

INDIA_CAVEATS = (
    "Indian mobile number portability and reassignment make prefix-based "
    "carrier or location claims unreliable.",
    "This tool does not infer a person's state, city, district, telecom circle, "
    "or current location from an Indian number prefix.",
    "Numbering-plan region IN is not the user's location.",
)

EPILOG = """\
Attribution (plain-text URLs; this tool does not open or contact them):
  GitHub: https://github.com/mrdineshpathro
  Instagram: https://www.instagram.com/mr_dineshpatro
  Buy me a coffee: https://buymeacoffee.com/mrdineshpatro

Privacy:
  Use this tool only for numbers you own or are authorized to check.
  Results are numbering-plan metadata from local package data, not a live
  lookup. The tool does not identify people, owners, addresses, accounts,
  or current location. Default analysis makes no network requests.
  --web-links only prints URLs. --open-web-search is not offline and needs
  explicit confirmation; the browser may send the number to a search provider.

Config (optional, never created automatically; never put phone numbers in it):
  ~/.config/phone-metadata/config.toml
  Disable with --no-config or PHONE_METADATA_NO_CONFIG=1
  See man phone-metadata and the README for fields, CSV, and offline packaging.
"""
