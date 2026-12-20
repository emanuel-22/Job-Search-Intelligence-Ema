"""Job board adapters (search/feed sources): GetOnBoard, Himalayas and Remotive.

Fields verified live on 2026-12-19 (docs/SOURCES_POLICY.md §3.2). Each source keeps its search
terms in `config["queries"]`. Pagination is capped (`max_pages`) to stay a light, polite client.
"""

from collections.abc import Iterator
from datetime import UTC
from typing import Any

from app.modules.discovery.adapters.base import ApiAdapter, from_epoch, sections, text_of
from app.modules.discovery.dates import parse_iso
from app.modules.discovery.ports import FetchWindow, ParseContext, RawItem
from app.modules.discovery.schemas import PostingCandidate, WorkMode

# --- GetOnBoard ------------------------------------------------------------------------------

# Catalogs from /api/v0/seniorities and /api/v0/modalities (verified 2026-12-19).
GOB_SENIORITY = {1: "intern", 2: "junior", 3: "semi-senior", 4: "senior", 5: "expert"}
GOB_MODALITY = {1: "Full time", 2: "Part time", 3: "Freelance", 4: "Internship"}
GOB_WORK_MODE: dict[str, WorkMode] = {
    "fully_remote": "remote",
    "remote_local": "remote",
    "hybrid": "hybrid",
    "no_remote": "onsite",
}


def _relation_id(attributes: dict[str, Any], name: str) -> int | None:
    data = (attributes.get(name) or {}).get("data") or {}
    try:
        return int(data.get("id"))
    except (TypeError, ValueError):
        return None


class GetOnBoardAdapter(ApiAdapter):
    name = "getonbrd"
    URL = "https://www.getonbrd.com/api/v0/search/jobs"

    def fetch(self, window: FetchWindow) -> Iterator[RawItem]:
        seen: set[str] = set()
        max_pages = int(self.config.get("max_pages", 3))
        for query in self.config.get("queries", []):
            for page in range(1, max_pages + 1):
                data = self.fetcher.get_json(
                    self.URL,
                    params={
                        "query": query,
                        "per_page": 100,
                        "page": page,
                        "expand": '["company"]',
                    },
                )
                jobs = data.get("data", [])
                for job in jobs:
                    if job["id"] not in seen:
                        seen.add(job["id"])
                        yield RawItem(
                            payload=job,
                            external_id=job["id"],
                            url=(job.get("links") or {}).get("public_url"),
                        )
                # Results come newest first: stop once a page reaches before the window.
                oldest = from_epoch((jobs[-1]["attributes"] if jobs else {}).get("published_at"))
                total_pages = (data.get("meta") or {}).get("total_pages", page)
                if not jobs or page >= total_pages or (oldest and oldest < window.start):
                    break

    def parse(self, item: RawItem, ctx: ParseContext) -> PostingCandidate:
        a = item.payload["attributes"]
        company = (((a.get("company") or {}).get("data") or {}).get("attributes") or {}).get("name")
        posted = from_epoch(a.get("published_at"))
        countries = [c for c in a.get("countries") or [] if c]
        has_salary = bool(a.get("min_salary") or a.get("max_salary"))
        return PostingCandidate(
            external_id=item.external_id,
            title=a["title"],
            company=company,
            location=", ".join(countries) or None,
            work_mode=GOB_WORK_MODE.get(a.get("remote_modality") or "", "unknown"),
            seniority=GOB_SENIORITY.get(_relation_id(a, "seniority") or 0),
            employment_type=GOB_MODALITY.get(_relation_id(a, "modality") or 0),
            description=sections(
                (a.get("description_headline"), a.get("description")),
                (a.get("functions_headline"), a.get("functions")),
                (a.get("desirable_headline"), a.get("desirable")),
                (a.get("benefits_headline"), a.get("benefits")),
                (None, a.get("projects")),
            ),
            salary_min=a.get("min_salary") or a.get("max_salary"),
            salary_max=a.get("max_salary") if a.get("min_salary") else None,
            # GetOnBoard shows salaries as gross USD per month on its site (assumption to
            # verify against its API docs; see docs/SOURCES_POLICY.md).
            salary_currency="USD" if has_salary else None,
            salary_period="monthly" if has_salary else None,
            url=(item.payload.get("links") or {}).get("public_url"),
            posted_at=posted,
            date_confidence="confirmed" if posted else "unknown",
            date_source="api_field" if posted else "none",
            structured=True,
        )


# --- Himalayas -------------------------------------------------------------------------------

HIMALAYAS_SENIORITY = {
    "entry-level": "junior",
    "mid-level": "semi-senior",
    "senior": "senior",
    "manager": "manager",
    "director": "manager",
    "executive": "manager",
}
# Himalayas names countries in English; only the codes used in `config["country"]` matter.
_COUNTRY_NAMES = {"AR": "Argentina", "UY": "Uruguay", "CL": "Chile", "ES": "Spain", "MX": "Mexico"}
HIMALAYAS_PERIODS = {"annual": "yearly", "yearly": "yearly", "monthly": "monthly"}


class HimalayasAdapter(ApiAdapter):
    """Remote-only board. Uses the search endpoint (the browse feed is global and huge)."""

    name = "himalayas"
    URL = "https://himalayas.app/jobs/api/search"

    def fetch(self, window: FetchWindow) -> Iterator[RawItem]:
        seen: set[str] = set()
        scopes: list[dict[str, str]] = []
        if self.config.get("country"):
            scopes.append({"country": self.config["country"]})
        if self.config.get("worldwide", True):
            scopes.append({"worldwide": "true"})
        max_pages = int(self.config.get("max_pages", 2))
        for query in self.config.get("queries", []):
            for scope in scopes:
                for page in range(1, max_pages + 1):
                    data = self.fetcher.get_json(
                        self.URL, params={"q": query, "page": page, "sort": "recent", **scope}
                    )
                    jobs = data.get("jobs", [])
                    for job in jobs:
                        key = job.get("guid") or job.get("applicationLink")
                        if key and key not in seen:
                            seen.add(key)
                            yield RawItem(
                                payload=job, external_id=key, url=job.get("applicationLink")
                            )
                    if len(jobs) < int(data.get("limit", 20) or 20):
                        break

    def parse(self, item: RawItem, ctx: ParseContext) -> PostingCandidate:
        job = item.payload
        posted = from_epoch(job.get("pubDate"))
        restrictions = [r for r in job.get("locationRestrictions") or [] if r]
        # Long lists ("Anguilla, Antigua and Barbuda, Argentina...") get clipped downstream:
        # put the configured country first so it is never the part that is cut.
        preferred = _COUNTRY_NAMES.get(str(self.config.get("country") or "").upper())
        if preferred in restrictions:
            restrictions.remove(preferred)
            restrictions.insert(0, preferred)
        seniority = next(
            (
                HIMALAYAS_SENIORITY[s.lower()]
                for s in job.get("seniority") or []
                if s.lower() in HIMALAYAS_SENIORITY
            ),
            None,
        )
        return PostingCandidate(
            external_id=item.external_id,
            title=job["title"],
            company=job.get("companyName"),
            location=", ".join(restrictions) if restrictions else "Worldwide",
            work_mode="remote",
            seniority=seniority,
            employment_type=job.get("employmentType"),
            description=text_of(job.get("description")) or job.get("excerpt") or "",
            salary_min=job.get("minSalary"),
            salary_max=job.get("maxSalary") if job.get("minSalary") else None,
            salary_currency=job.get("currency") if job.get("minSalary") else None,
            salary_period=HIMALAYAS_PERIODS.get(str(job.get("salaryPeriod") or "").lower())  # type: ignore[arg-type]
            if job.get("minSalary")
            else None,
            url=job.get("applicationLink"),  # used unmodified, as Himalayas requires
            apply_url=job.get("applicationLink"),
            posted_at=posted,
            date_confidence="confirmed" if posted else "unknown",
            date_source="api_field" if posted else "none",
            structured=True,
        )


# --- Remotive --------------------------------------------------------------------------------


class RemotiveAdapter(ApiAdapter):
    """Remote jobs, published with a 24 h delay; at most ~4 calls per day (their terms).

    The delay is covered with `config["extra_lookback_hours"]` (the window starts earlier) and
    the call limit with `config["min_interval_hours"]` (the run skips the source if too soon).
    """

    name = "remotive"
    URL = "https://remotive.com/api/remote-jobs"

    def fetch(self, window: FetchWindow) -> Iterator[RawItem]:
        params = {"search": self.config["search"]} if self.config.get("search") else None
        data = self.fetcher.get_json(self.URL, params=params)
        for job in data.get("jobs", []):
            yield RawItem(payload=job, external_id=str(job["id"]), url=job.get("url"))

    def parse(self, item: RawItem, ctx: ParseContext) -> PostingCandidate:
        job = item.payload
        posted = parse_iso(job.get("publication_date"), UTC)  # naive timestamps are UTC
        description = text_of(job.get("description"))
        if job.get("salary"):
            description = f"Salario publicado: {job['salary']}\n\n{description}"
        return PostingCandidate(
            external_id=item.external_id,
            title=job["title"],
            company=job.get("company_name"),
            location=job.get("candidate_required_location") or None,
            work_mode="remote",
            employment_type=job.get("job_type"),
            description=description,
            url=job.get("url"),  # link back to Remotive, as its terms require
            posted_at=posted,
            date_confidence="confirmed" if posted else "unknown",
            date_source="api_field" if posted else "none",
            structured=True,
        )
