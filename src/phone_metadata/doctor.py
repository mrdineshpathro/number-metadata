"""Local environment diagnostics. No network. No phone numbers."""

from __future__ import annotations

import platform
import sys
from typing import Any

import phonenumbers
from phonenumbers import shortnumberinfo

from phone_metadata import __version__
from phone_metadata.constants import SOURCE_LABEL
from phone_metadata.schema import SCHEMA_VERSION

__all__ = ["doctor_report"]


def doctor_report() -> dict[str, Any]:
    """Return a JSON-serializable diagnostics object."""
    regions = phonenumbers.SUPPORTED_REGIONS
    short_regions = shortnumberinfo.SUPPORTED_SHORT_REGIONS
    in_venv = sys.prefix != getattr(sys, "base_prefix", sys.prefix)
    return {
        "schema_version": SCHEMA_VERSION,
        "ok": True,
        "source": SOURCE_LABEL,
        "live_lookup": False,
        "identifies_person": False,
        "network": False,
        "python": {
            "version": platform.python_version(),
            "implementation": platform.python_implementation(),
            "executable": "python3",
        },
        "phone_metadata": {
            "version": __version__,
        },
        "phonenumbers": {
            "version": getattr(phonenumbers, "__version__", "unknown"),
            "supported_regions": len(regions),
            "supported_short_regions": len(short_regions),
            "local_metadata": bool(regions),
        },
        "india": {
            "region": "IN",
            "supported": "IN" in regions,
            "calling_code": phonenumbers.country_code_for_region("IN"),
            "calling_code_regions": list(phonenumbers.region_codes_for_country_code(91)),
            "short_number_metadata": "IN" in short_regions,
            "note": (
                "India support uses local phonenumbers metadata only. "
                "Not every number type is guaranteed; see --region-info IN."
            ),
        },
        "runtime": {
            "virtualenv": in_venv,
            "root_not_required": True,
        },
        "note": (
            "Local diagnostics only. No phone number is required, no network "
            "connection is made, and no submitted numbers are displayed."
        ),
    }
