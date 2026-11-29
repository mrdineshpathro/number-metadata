"""Offline phone-number numbering-plan metadata checker."""

from __future__ import annotations

from phone_metadata.lookup import analyze_number, compare_numbers, inspect_number

__all__ = [
    "__version__",
    "analyze_number",
    "compare_numbers",
    "inspect_number",
]

__version__ = "1.5.0"
