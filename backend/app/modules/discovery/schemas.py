"""Discovery contracts (Pydantic v2).

- `PostingCandidate`: what an adapter extracts from a raw document, before normalization and
  deduplication. Every adapter (manual now, APIs in Iteration 3) produces this same shape.
- `ManualImportIn`: what the user submits (pasted text, saved HTML, link and optional fields).
- `*Out`: API responses.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StringConstraints, model_validator

WorkMode = Literal["remote", "hybrid", "onsite", "unknown"]
DateConfidence = Literal["confirmed", "estimated", "unknown"]
DateSource = Literal["api_field", "structured_data", "relative_text", "user_input", "none"]
SightingChange = Literal["new", "updated", "unchanged", "reposted"]
MatchedBy = Literal["external_id", "link", "fingerprint", "content"]
PostingStatus = Literal["open", "closed", "discarded"]
IngestOutcome = Literal["new", "updated", "unchanged", "reposted", "discarded"]
PostingView = Literal["active", "unverified", "discarded"]

MAX_CONTENT_CHARS = 500_000
Email = Annotated[str, StringConstraints(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=320)]


class PostingCandidate(BaseModel):
    """Source-agnostic extraction result. Unknown values stay None/"unknown" (never guessed)."""

    external_id: str | None = None
    title: str = Field(min_length=1, max_length=300)
    company: str | None = None
    location: str | None = None
    work_mode: WorkMode = "unknown"
    seniority: str | None = Field(
        default=None, description="Declared by the source; otherwise detected from the title."
    )
    employment_type: str | None = None
    description: str = ""
    salary_min: Decimal | None = None
    salary_max: Decimal | None = None
    salary_currency: str | None = None
    salary_period: Literal["monthly", "yearly"] | None = None
    url: str | None = None
    apply_url: str | None = None
    apply_email: str | None = None
    posted_at: datetime | None = None
    date_confidence: DateConfidence = "unknown"
    date_source: DateSource = "none"
    source_updated_at: datetime | None = None
    structured: bool = Field(
        default=False, description="Came from structured data (JSON-LD/API), not free text."
    )


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ManualImportIn(StrictModel):
    """A posting the user brings in. Explicit fields override what is extracted from the content."""

    text: str | None = Field(default=None, max_length=MAX_CONTENT_CHARS)
    html: str | None = Field(
        default=None,
        max_length=MAX_CONTENT_CHARS,
        description="A saved job page; its JSON-LD JobPosting is used when present.",
    )
    url: HttpUrl | None = Field(
        default=None, description="Link to the posting (stored, not fetched)."
    )
    title: str | None = Field(default=None, max_length=300)
    company: str | None = Field(default=None, max_length=300)
    location: str | None = Field(default=None, max_length=300)
    work_mode: WorkMode | None = None
    posted_on: date | None = Field(default=None, description="Publication date read by the user.")
    apply_url: HttpUrl | None = None
    apply_email: Email | None = None
    origin: str | None = Field(
        default=None,
        max_length=100,
        description='Where it was found, e.g. "LinkedIn" or "Startups Argentina".',
    )

    @model_validator(mode="after")
    def _has_content(self) -> "ManualImportIn":
        if not (self.text or self.html):
            raise ValueError("provide the posting 'text' or the saved page 'html'")
        return self


class ManualBatchIn(StrictModel):
    items: list[ManualImportIn] = Field(min_length=1, max_length=200)


class IngestResultOut(BaseModel):
    posting_id: uuid.UUID
    outcome: IngestOutcome
    matched_by: MatchedBy | None = None
    discard_reason: str | None = None
    title: str


class DiscardIn(StrictModel):
    detail: str | None = Field(default=None, max_length=1000)


class DiscardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    reason: str
    detail: str | None
    rule_ref: str | None
    discarded_at: datetime
    reverted_at: datetime | None
    reverted_by: str | None = None


class SightingOut(BaseModel):
    id: uuid.UUID
    source_key: str
    source_label: str
    source_url: str | None
    seen_at: datetime
    change: SightingChange
    matched_by: MatchedBy | None


class PostingSummaryOut(BaseModel):
    id: uuid.UUID
    title: str
    company: str | None
    location: str | None
    work_mode: WorkMode
    seniority: str | None
    posted_at: datetime | None
    reposted_at: datetime | None
    first_discovered_at: datetime
    date_confidence: DateConfidence
    status: PostingStatus
    source_key: str
    canonical_url: str | None
    salary_min: Decimal | None
    salary_max: Decimal | None
    salary_currency: str | None
    salary_period: str | None
    discard_reason: str | None = None


class PostingDetailOut(PostingSummaryOut):
    description: str
    employment_type: str | None
    apply_channel: str
    apply_url: str | None
    apply_email: str | None
    source_updated_at: datetime | None
    last_seen_at: datetime
    closed_at: datetime | None
    date_source: DateSource
    link_status: str
    sightings: list[SightingOut]
    discards: list[DiscardOut]


class PostingListOut(BaseModel):
    items: list[PostingSummaryOut]
    total: int
    counts: dict[PostingView, int]


# --- search runs (ADR-0011) ------------------------------------------------------------------

RunMode = Literal["incremental", "custom"]
RunStatus = Literal["queued", "running", "succeeded", "partial", "failed", "interrupted"]
RunSourceStatus = Literal["pending", "running", "succeeded", "failed", "skipped"]


class SearchRunIn(StrictModel):
    mode: RunMode = "incremental"
    sources: list[str] | None = Field(
        default=None, description="Source keys to search; all enabled sources when omitted."
    )
    date_from: date | None = Field(default=None, description="Custom period start (inclusive).")
    date_to: date | None = Field(default=None, description="Custom period end (inclusive).")

    @model_validator(mode="after")
    def _custom_period(self) -> "SearchRunIn":
        if self.mode == "custom":
            if not (self.date_from and self.date_to):
                raise ValueError("a custom search needs 'date_from' and 'date_to'")
            if self.date_from > self.date_to:
                raise ValueError("'date_from' must not be after 'date_to'")
        return self


class RunSourceOut(BaseModel):
    source_key: str
    label: str
    adapter: str
    attribution: str | None
    status: RunSourceStatus
    window_start: datetime
    window_end: datetime
    started_at: datetime | None
    finished_at: datetime | None
    fetched: int
    out_of_window: int
    new_postings: int
    updated: int
    reposted: int
    duplicates: int
    discarded: int
    unconfirmed_date: int
    closed: int
    errors: int
    api_calls: int
    duration_ms: int | None
    error: str | None


class SearchRunOut(BaseModel):
    id: uuid.UUID
    trigger: str
    mode: RunMode
    status: RunStatus
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    heartbeat_at: datetime | None
    custom_from: datetime | None
    custom_to: datetime | None
    totals: dict[str, int]
    error_summary: str | None
    sources: list[RunSourceOut]


# --- sources (watchlist) ---------------------------------------------------------------------

SourceKind = Literal["snapshot", "search", "feed", "import"]


class SourceOut(BaseModel):
    key: str
    label: str
    kind: SourceKind
    adapter: str
    enabled: bool
    config: dict
    attribution: str | None
    last_success_window_end: datetime | None
    last_success_at: datetime | None
    last_attempt_at: datetime | None
    consecutive_failures: int
    last_error: str | None


class SourceCreateIn(StrictModel):
    """A board from its careers URL, or an explicit adapter + board."""

    careers_url: HttpUrl | None = None
    adapter: Literal["greenhouse", "lever", "ashby"] | None = None
    board: str | None = Field(default=None, max_length=200, pattern=r"^[A-Za-z0-9._-]+$")
    label: str | None = Field(default=None, max_length=200)

    @model_validator(mode="after")
    def _one_way(self) -> "SourceCreateIn":
        if bool(self.careers_url) == bool(self.adapter and self.board):
            raise ValueError("provide either 'careers_url' or both 'adapter' and 'board'")
        return self


class SourceUpdateIn(StrictModel):
    enabled: bool | None = None
    label: str | None = Field(default=None, min_length=1, max_length=200)
    queries: list[str] | None = Field(
        default=None, max_length=20, description="Search terms (GetOnBoard / Himalayas)."
    )
