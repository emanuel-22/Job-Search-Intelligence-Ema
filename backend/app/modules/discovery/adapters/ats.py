"""ATS board adapters (snapshot sources): Greenhouse, Lever and Ashby public job board APIs.

Endpoints and fields verified live on 2026-12-19 (docs/SOURCES_POLICY.md §3.1). One source per
company board; `config = {"board": "<token>", "region": "us"|"eu"}`.
"""

import html
from collections.abc import Iterator

from app.modules.discovery.adapters.base import ApiAdapter, from_epoch, sections, text_of
from app.modules.discovery.dates import parse_iso
from app.modules.discovery.normalize import detect_work_mode
from app.modules.discovery.ports import FetchWindow, ParseContext, RawItem
from app.modules.discovery.schemas import PostingCandidate, WorkMode

_WORKPLACE: dict[str, WorkMode] = {
    "remote": "remote",
    "hybrid": "hybrid",
    "onsite": "onsite",
    "on-site": "onsite",
    "in-office": "onsite",
}


def _workplace(value: str | None) -> WorkMode:
    return _WORKPLACE.get((value or "").strip().lower(), "unknown")


class GreenhouseAdapter(ApiAdapter):
    name = "greenhouse"
    snapshot = True

    def _base(self) -> str:
        eu = self.config.get("region") == "eu"
        return "https://boards-api.eu.greenhouse.io" if eu else "https://boards-api.greenhouse.io"

    def fetch(self, window: FetchWindow) -> Iterator[RawItem]:
        url = f"{self._base()}/v1/boards/{self.config['board']}/jobs"
        data = self.fetcher.get_json(url, params={"content": "true"})
        for job in data.get("jobs", []):
            yield RawItem(payload=job, external_id=str(job["id"]), url=job.get("absolute_url"))

    def parse(self, item: RawItem, ctx: ParseContext) -> PostingCandidate:
        job = item.payload
        posted = parse_iso(job.get("first_published"), ctx.timezone)
        # Some boards declare the work model as custom metadata ("Work Model: Hybrid").
        work_mode: WorkMode = "unknown"
        for meta in job.get("metadata") or []:
            name = str(meta.get("name", "")).lower()
            if any(k in name for k in ("work model", "workplace", "remote", "modalidad")):
                work_mode = detect_work_mode(str(meta.get("value") or ""))
        return PostingCandidate(
            external_id=item.external_id,
            title=job["title"],
            company=job.get("company_name") or self.label,
            location=(job.get("location") or {}).get("name"),
            work_mode=work_mode,
            # The list endpoint returns the HTML entity-escaped.
            description=text_of(html.unescape(job.get("content") or "")),
            url=job.get("absolute_url"),
            apply_url=job.get("absolute_url"),
            posted_at=posted,
            date_confidence="confirmed" if posted else "unknown",
            date_source="api_field" if posted else "none",
            source_updated_at=parse_iso(job.get("updated_at"), ctx.timezone),
            structured=True,
        )


_LEVER_PERIODS = {"per-year-salary": "yearly", "per-month-salary": "monthly"}


class LeverAdapter(ApiAdapter):
    name = "lever"
    snapshot = True

    def fetch(self, window: FetchWindow) -> Iterator[RawItem]:
        host = "api.eu.lever.co" if self.config.get("region") == "eu" else "api.lever.co"
        data = self.fetcher.get_json(
            f"https://{host}/v0/postings/{self.config['board']}", params={"mode": "json"}
        )
        for job in data if isinstance(data, list) else []:
            yield RawItem(payload=job, external_id=job["id"], url=job.get("hostedUrl"))

    def parse(self, item: RawItem, ctx: ParseContext) -> PostingCandidate:
        job = item.payload
        categories = job.get("categories") or {}
        posted = from_epoch(job.get("createdAt"), milliseconds=True)
        salary = job.get("salaryRange") or {}
        lists = [(entry.get("text"), entry.get("content")) for entry in job.get("lists") or []]
        description = "\n\n".join(
            part
            for part in (
                job.get("descriptionPlain") or text_of(job.get("description")),
                sections(*lists),
                job.get("additionalPlain") or "",
            )
            if part
        )
        locations = categories.get("allLocations") or [categories.get("location")]
        return PostingCandidate(
            external_id=item.external_id,
            title=job["text"],
            company=self.config.get("company") or self.label,
            location=" / ".join(loc for loc in locations if loc) or None,
            work_mode=_workplace(job.get("workplaceType")),
            employment_type=categories.get("commitment"),
            description=description,
            salary_min=salary.get("min"),
            salary_max=salary.get("max"),
            salary_currency=salary.get("currency") if salary.get("min") else None,
            salary_period=_LEVER_PERIODS.get(salary.get("interval", "")),  # type: ignore[arg-type]
            url=job.get("hostedUrl"),
            apply_url=job.get("applyUrl") or job.get("hostedUrl"),
            posted_at=posted,
            date_confidence="confirmed" if posted else "unknown",
            date_source="api_field" if posted else "none",
            structured=True,
        )


_ASHBY_INTERVALS = {"1 YEAR": "yearly", "1 MONTH": "monthly"}


class AshbyAdapter(ApiAdapter):
    name = "ashby"
    snapshot = True

    def fetch(self, window: FetchWindow) -> Iterator[RawItem]:
        data = self.fetcher.get_json(
            f"https://api.ashbyhq.com/posting-api/job-board/{self.config['board']}",
            params={"includeCompensation": "true"},
        )
        for job in data.get("jobs", []):
            if job.get("isListed", True):
                yield RawItem(payload=job, external_id=job["id"], url=job.get("jobUrl"))

    def parse(self, item: RawItem, ctx: ParseContext) -> PostingCandidate:
        job = item.payload
        posted = parse_iso(job.get("publishedAt"), ctx.timezone)
        work_mode = _workplace(job.get("workplaceType"))
        if work_mode == "unknown" and job.get("isRemote"):
            work_mode = "remote"
        locations = [job.get("location")] + [
            loc.get("location") for loc in job.get("secondaryLocations") or []
        ]
        salary = next(
            (
                c
                for c in (job.get("compensation") or {}).get("summaryComponents") or []
                if c.get("compensationType") == "Salary" and c.get("minValue")
            ),
            {},
        )
        return PostingCandidate(
            external_id=item.external_id,
            title=job["title"],
            company=self.config.get("company") or self.label,
            location=" / ".join(loc for loc in locations if loc) or None,
            work_mode=work_mode,
            employment_type=job.get("employmentType"),
            description=job.get("descriptionPlain") or text_of(job.get("descriptionHtml")),
            salary_min=salary.get("minValue"),
            salary_max=salary.get("maxValue"),
            salary_currency=salary.get("currencyCode"),
            salary_period=_ASHBY_INTERVALS.get(salary.get("interval", "")),  # type: ignore[arg-type]
            url=job.get("jobUrl"),
            apply_url=job.get("applyUrl") or job.get("jobUrl"),
            posted_at=posted,
            date_confidence="confirmed" if posted else "unknown",
            date_source="api_field" if posted else "none",
            structured=True,
        )
