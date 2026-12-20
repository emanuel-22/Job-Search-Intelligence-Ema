"""Pure pipeline step: candidate -> normalized, identified posting fields (no database).

`prepare()` fills what the adapter could not (work mode, salary, apply e-mail/link read from
the text) and derives every value used for deduplication: canonical URL / link key,
fingerprint and content hash. `derive()` recomputes the derived values after a merge, so a
created posting and an updated one always follow exactly the same rules.
"""

import hashlib
import json
from dataclasses import asdict, dataclass, replace
from datetime import datetime
from decimal import Decimal

from app.modules.discovery.normalize import (
    detect_seniority,
    detect_work_mode,
    fingerprint,
    normalize_company,
    normalize_location,
    normalize_title,
    parse_salary,
)
from app.modules.discovery.schemas import PostingCandidate
from app.modules.discovery.urls import canonicalize, find_emails, find_urls, is_platform_url

CONFIDENCE_RANK = {"unknown": 0, "estimated": 1, "confirmed": 2}

# Fields whose change means "the posting content was updated" (ADR-0015).
CONTENT_FIELDS = (
    "title",
    "company_name_raw",
    "location",
    "work_mode",
    "employment_type",
    "description",
    "salary_min",
    "salary_max",
    "salary_currency",
    "salary_period",
    "apply_url",
    "apply_email",
)


@dataclass(frozen=True)
class PreparedPosting:
    external_id: str | None
    title: str
    company_name_raw: str | None
    location: str | None
    work_mode: str
    employment_type: str | None
    description: str
    salary_min: Decimal | None
    salary_max: Decimal | None
    salary_currency: str | None
    salary_period: str | None
    url: str | None
    apply_url: str | None
    apply_email: str | None
    posted_at: datetime | None
    date_confidence: str
    date_source: str
    source_updated_at: datetime | None
    declared_seniority: str | None = None
    # Derived:
    company_normalized: str | None = None
    title_normalized: str = ""
    seniority: str | None = None
    location_normalized: str | None = None
    canonical_url: str | None = None
    link_key: str | None = None
    fingerprint: str = ""
    content_hash: str = ""
    apply_channel: str = "unknown"


MAX_EXTERNAL_ID = 200


def clip(value: str | None, limit: int) -> str | None:
    """Fit free text into a bounded column (e.g. a board listing 40 allowed countries)."""
    value = (value or "").strip()
    if not value:
        return None
    return value if len(value) <= limit else value[: limit - 1].rstrip(" ,;/") + "…"


def bounded_id(value: str | None) -> str | None:
    """Identifiers are never truncated (two cut ids could collide): long ones are hashed."""
    if value is None or len(value) <= MAX_EXTERNAL_ID:
        return value
    return "sha256:" + hashlib.sha256(value.encode("utf-8")).hexdigest()


def prepare(candidate: PostingCandidate) -> PreparedPosting:
    text = candidate.description
    work_mode = candidate.work_mode
    if work_mode == "unknown":
        work_mode = detect_work_mode(f"{candidate.title}\n{candidate.location or ''}")
    if work_mode == "unknown":
        work_mode = detect_work_mode(text)

    salary_fields: dict[str, object] = {
        "salary_min": candidate.salary_min,
        "salary_max": candidate.salary_max,
        "salary_currency": candidate.salary_currency,
        "salary_period": candidate.salary_period,
    }
    if candidate.salary_min is None and (salary := parse_salary(f"{candidate.title}\n{text}")):
        salary_fields = {
            "salary_min": salary.minimum,
            "salary_max": salary.maximum,
            "salary_currency": salary.currency,
            "salary_period": salary.period,
        }

    apply_url = candidate.apply_url or _ats_link_in(text)
    apply_email = candidate.apply_email or next(iter(find_emails(text)), None)

    prepared = PreparedPosting(
        external_id=bounded_id(candidate.external_id),
        title=candidate.title.strip(),
        company_name_raw=clip(candidate.company, 300),
        location=clip(candidate.location, 300),
        work_mode=work_mode,
        employment_type=clip(candidate.employment_type, 64),
        description=text,
        url=candidate.url or apply_url,
        apply_url=apply_url,
        apply_email=apply_email,
        posted_at=candidate.posted_at,
        date_confidence=candidate.date_confidence,
        date_source=candidate.date_source,
        source_updated_at=candidate.source_updated_at,
        declared_seniority=candidate.seniority,
        **salary_fields,  # type: ignore[arg-type]
    )
    return derive(prepared)


def derive(p: PreparedPosting) -> PreparedPosting:
    company_normalized = normalize_company(p.company_name_raw) if p.company_name_raw else None
    title_normalized = normalize_title(p.title)
    location_normalized = normalize_location(p.location)
    identity = canonicalize(p.url) or canonicalize(p.apply_url)
    return replace(
        p,
        company_normalized=company_normalized or None,
        title_normalized=title_normalized,
        seniority=p.declared_seniority or detect_seniority(p.title),
        location_normalized=location_normalized,
        canonical_url=identity.canonical_url if identity else None,
        link_key=identity.link_key if identity else None,
        fingerprint=fingerprint(
            company_normalized, title_normalized, location_normalized or p.work_mode
        ),
        content_hash=content_hash(p),
        apply_channel=_apply_channel(p),
    )


def _stable(value: object) -> str:
    # Decimal("2800000.00") from the DB and Decimal("2800000") from the parser must hash equal.
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    return str(value)


def content_hash(p: object) -> str:
    """Hash of the content fields; works on a PreparedPosting and on a JobPosting row alike."""
    values = {name: getattr(p, name) for name in CONTENT_FIELDS}
    canonical = json.dumps(values, sort_keys=True, default=_stable, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _apply_channel(p: PreparedPosting) -> str:
    if p.apply_url and not is_platform_url(p.apply_url):
        return "external_url"
    if p.apply_email:
        return "email"
    if p.url and is_platform_url(p.url):
        return "platform"
    if p.url:
        return "external_url"
    return "unknown"


def _ats_link_in(text: str) -> str | None:
    """A Greenhouse/Lever/Ashby link written in the text is the original application link."""
    for url in find_urls(text):
        identity = canonicalize(url)
        if identity and not identity.link_key.startswith(("url:", "linkedin:")):
            return url
    return None


def as_dict(p: PreparedPosting) -> dict[str, object]:
    return asdict(p)
