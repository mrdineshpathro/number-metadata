"""Numbering-plan catalog queries from local phonenumbers metadata.

These helpers never invent numbering ranges or print subscriber numbers.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Sequence

import phonenumbers
from phonenumbers import shortnumberinfo
from phonenumbers.phonemetadata import PhoneMetadata

from phone_metadata.constants import SOURCE_LABEL, TYPE_CATEGORY_NOTE
from phone_metadata.errors import UnsupportedCallingCodeError, UnsupportedRegionError
from phone_metadata.lookup import NUMBER_TYPE_NAMES, normalize_region

__all__ = [
    "CallingCodeInfo",
    "RegionInfo",
    "RegionRow",
    "calling_code_info",
    "list_supported_regions",
    "parse_calling_code",
    "region_info",
]

_TYPE_ATTRS: tuple[tuple[str, str], ...] = (
    ("fixed_line", "fixed_line"),
    ("mobile", "mobile"),
    ("toll_free", "toll_free"),
    ("premium_rate", "premium_rate"),
    ("shared_cost", "shared_cost"),
    ("voip", "voip"),
    ("personal_number", "personal_number"),
    ("pager", "pager"),
    ("uan", "uan"),
    ("voicemail", "voicemail"),
)


@dataclass(frozen=True)
class RegionRow:
    region: str
    calling_code: Optional[int]
    shared_calling_code: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "region": self.region,
            "calling_code": self.calling_code,
            "shared_calling_code": self.shared_calling_code,
        }


@dataclass(frozen=True)
class CallingCodeInfo:
    calling_code: int
    regions: Sequence[str]
    main_region: Optional[str]
    shared: bool
    non_geographic: bool

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "ok": True,
            "source": SOURCE_LABEL,
            "live_lookup": False,
            "identifies_person": False,
            "calling_code": self.calling_code,
            "shared": self.shared,
            "non_geographic": self.non_geographic,
            "main_region": self.main_region,
            "regions": list(self.regions),
            "note": (
                "A calling code does not identify one country or the caller's "
                "location. Shared codes (for example +1 NANPA) cover multiple "
                "numbering-plan regions. This is local metadata, not a live lookup."
            ),
        }


@dataclass(frozen=True)
class RegionInfo:
    region: str
    supported: bool
    calling_code: Optional[int]
    shared_calling_code: bool
    regions_sharing_code: Sequence[str]
    main_region_for_code: Optional[str]
    national_prefix: Optional[str]
    international_prefix: Optional[str]
    mobile_number_portable: Optional[bool]
    number_type_categories: Sequence[str]
    short_number_metadata: bool

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "ok": True,
            "source": SOURCE_LABEL,
            "live_lookup": False,
            "identifies_person": False,
            "region": self.region,
            "supported": self.supported,
            "calling_code": self.calling_code,
            "shared_calling_code": self.shared_calling_code,
            "regions_sharing_code": list(self.regions_sharing_code),
            "main_region_for_code": self.main_region_for_code,
            "national_prefix": self.national_prefix,
            "international_prefix": self.international_prefix,
            "mobile_number_portable": self.mobile_number_portable,
            "number_type_categories": list(self.number_type_categories),
            "short_number_metadata": self.short_number_metadata,
            "number_type_note": TYPE_CATEGORY_NOTE,
            "note": (
                "Region profile from local numbering-plan metadata. No numbering "
                "ranges or subscriber numbers are shown. A region is not a "
                "person's current location."
            ),
        }


def list_supported_regions() -> list[RegionRow]:
    rows: list[RegionRow] = []
    for region in sorted(phonenumbers.SUPPORTED_REGIONS):
        code = phonenumbers.country_code_for_region(region) or None
        shared = False
        if code:
            peers = phonenumbers.region_codes_for_country_code(code)
            shared = _is_shared(peers)
        rows.append(
            RegionRow(region=region, calling_code=code, shared_calling_code=shared)
        )
    return rows


def parse_calling_code(raw: str) -> int:
    text = (raw or "").strip()
    if text.startswith("+"):
        text = text[1:].strip()
    if not text.isdigit():
        raise UnsupportedCallingCodeError(
            f"Calling code {raw!r} is not a numeric country calling code. "
            "Example: --calling-code-info 1"
        )
    value = int(text)
    if value <= 0:
        raise UnsupportedCallingCodeError(
            f"Calling code {raw!r} is not a positive country calling code."
        )
    return value


def calling_code_info(code: int) -> CallingCodeInfo:
    regions = tuple(phonenumbers.region_codes_for_country_code(code) or ())
    if not regions:
        raise UnsupportedCallingCodeError(
            f"Calling code +{code} is not present in the local phonenumbers "
            "metadata. A calling code does not identify a caller location."
        )
    non_geo = all(item == "001" for item in regions)
    shared = _is_shared(regions)
    main = phonenumbers.region_code_for_country_code(code) or None
    if main == "ZZ":
        main = None
    if non_geo:
        main = "001"
    return CallingCodeInfo(
        calling_code=code,
        regions=regions,
        main_region=main,
        shared=shared,
        non_geographic=non_geo,
    )


def region_info(region: str) -> RegionInfo:
    normalized = normalize_region(region)
    if normalized is None:
        raise UnsupportedRegionError(
            "A numbering-plan region is required, for example --region-info GB."
        )
    code = phonenumbers.country_code_for_region(normalized) or None
    peers: Sequence[str] = ()
    main = None
    shared = False
    if code:
        peers = tuple(phonenumbers.region_codes_for_country_code(code) or ())
        shared = _is_shared(peers)
        main = phonenumbers.region_code_for_country_code(code) or None
        if main == "ZZ":
            main = None
    metadata = PhoneMetadata.metadata_for_region(normalized)
    categories = _categories_for_metadata(metadata)
    ndd = phonenumbers.ndd_prefix_for_region(normalized, True) or None
    intl = getattr(metadata, "international_prefix", None) if metadata else None
    portable = None
    if metadata is not None:
        portable = bool(getattr(metadata, "mobile_number_portable_region", False))
    short_meta = normalized in shortnumberinfo.SUPPORTED_SHORT_REGIONS
    return RegionInfo(
        region=normalized,
        supported=normalized in phonenumbers.SUPPORTED_REGIONS,
        calling_code=code,
        shared_calling_code=shared,
        regions_sharing_code=peers,
        main_region_for_code=main,
        national_prefix=ndd,
        international_prefix=intl or None,
        mobile_number_portable=portable,
        number_type_categories=categories,
        short_number_metadata=bool(short_meta),
    )


def _is_shared(regions: Sequence[str]) -> bool:
    meaningful = [item for item in regions if item and item != "001"]
    return len(meaningful) > 1


def _categories_for_metadata(metadata: Optional[PhoneMetadata]) -> tuple[str, ...]:
    if metadata is None:
        return tuple(NUMBER_TYPE_NAMES.values())
    found: list[str] = []
    for attr, name in _TYPE_ATTRS:
        desc = getattr(metadata, attr, None)
        pattern = getattr(desc, "national_number_pattern", None) if desc else None
        if pattern:
            found.append(name)
    return tuple(found)
