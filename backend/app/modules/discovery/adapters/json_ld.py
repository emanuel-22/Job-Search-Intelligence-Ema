"""Map a schema.org `JobPosting` (JSON-LD) to a `PostingCandidate`.

Reused by the manual import (saved pages) and, in Release 1, by the company-portal adapter.
Only documented schema.org properties are read; anything unexpected is ignored.
"""

from decimal import Decimal, InvalidOperation
from typing import Any

from app.modules.discovery.dates import parse_iso
from app.modules.discovery.html_extract import html_to_text
from app.modules.discovery.ports import ParseContext
from app.modules.discovery.schemas import PostingCandidate

_UNIT_PERIODS = {"MONTH": "monthly", "YEAR": "yearly"}


def _text(value: Any) -> str | None:
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, dict):
        return _text(value.get("name") or value.get("value"))
    if isinstance(value, list) and value:
        return _text(value[0])
    return None


def _decimal(value: Any) -> Decimal | None:
    try:
        return Decimal(str(value)) if value not in (None, "") else None
    except InvalidOperation:
        return None


def _location(value: Any) -> str | None:
    places = value if isinstance(value, list) else [value]
    names: list[str] = []
    for place in places:
        if not isinstance(place, dict):
            continue
        address = place.get("address", {})
        if isinstance(address, str):
            names.append(address)
            continue
        parts = [
            _text(address.get(k)) for k in ("addressLocality", "addressRegion", "addressCountry")
        ]
        label = ", ".join(p for p in parts if p)
        if label:
            names.append(label)
    return " / ".join(dict.fromkeys(names)) or None


def candidate_from_json_ld(data: dict[str, Any], ctx: ParseContext) -> PostingCandidate | None:
    title = _text(data.get("title"))
    if not title:
        return None
    posted_at = parse_iso(_text(data.get("datePosted")), ctx.timezone)

    salary = data.get("baseSalary") if isinstance(data.get("baseSalary"), dict) else {}
    amount = salary.get("value") if isinstance(salary.get("value"), dict) else {}
    minimum = _decimal(amount.get("minValue") or amount.get("value"))
    maximum = _decimal(amount.get("maxValue"))
    currency = _text(salary.get("currency"))

    location_type = str(data.get("jobLocationType", "")).upper()
    identifier = data.get("identifier")
    description = data.get("description") or ""

    return PostingCandidate(
        external_id=_text(identifier),
        title=title[:300],
        company=_text(data.get("hiringOrganization")),
        location=_location(data.get("jobLocation")),
        work_mode="remote" if location_type == "TELECOMMUTE" else "unknown",
        employment_type=_text(data.get("employmentType")),
        description=html_to_text(description) if "<" in description else description,
        salary_min=minimum,
        salary_max=maximum if maximum and minimum and maximum >= minimum else None,
        salary_currency=currency.upper()[:3] if currency and minimum else None,
        salary_period=_UNIT_PERIODS.get(str(amount.get("unitText", "")).upper()),
        url=_text(data.get("url")),
        posted_at=posted_at,
        date_confidence="confirmed" if posted_at else "unknown",
        date_source="structured_data" if posted_at else "none",
        structured=True,
    )
