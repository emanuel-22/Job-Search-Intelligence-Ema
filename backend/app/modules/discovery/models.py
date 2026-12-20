"""Job Discovery persistence (see docs/DATA_MODEL.md, "Job Discovery").

Pipeline tables:
- `sources`: where postings come from (the `manual` import source is seeded by the migration).
- `raw_documents`: what a source delivered, verbatim (deduplicated by content hash per source).
- `job_postings`: the canonical posting; one row per real-world vacancy.
- `job_sightings`: every time a source showed us a posting (multi-source dedup + traceability).
- `posting_discards`: why a posting was discarded; reversible (`reverted_at`).
- `source_sync_state`: the per-source cursor of the incremental search (ADR-0011).
- `search_runs` / `search_run_sources`: each on-demand search and its per-source progress.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Index, Numeric, String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, TimestampMixin

SOURCE_KINDS = ("snapshot", "search", "feed", "import")
WORK_MODES = ("remote", "hybrid", "onsite", "unknown")
APPLY_CHANNELS = ("external_url", "email", "platform", "unknown")
DATE_CONFIDENCES = ("confirmed", "estimated", "unknown")
DATE_SOURCES = ("api_field", "structured_data", "relative_text", "user_input", "none")
POSTING_STATUSES = ("open", "closed", "discarded")
LINK_STATUSES = ("ok", "invalid", "unchecked")
RUN_MODES = ("incremental", "custom")
RUN_TRIGGERS = ("manual", "scheduled")
RUN_STATUSES = ("queued", "running", "succeeded", "partial", "failed", "interrupted")
ACTIVE_RUN_STATUSES = ("queued", "running")
RUN_SOURCE_STATUSES = ("pending", "running", "succeeded", "failed", "skipped")
SIGHTING_CHANGES = ("new", "updated", "unchanged", "reposted")
MATCHED_BY = ("external_id", "link", "fingerprint", "content")
REVERTED_BY = ("rule", "user")
DISCARD_REASONS = (
    "duplicate",
    "closed",
    "invalid_link",
    "not_a_job",
    "filter_work_mode",
    "filter_location",
    "filter_salary",
    "filter_excluded_company",
    "filter_excluded_keyword",
    "filter_language",
    "filter_seniority",
    "manual",
)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Source(TimestampMixin, Base):
    __tablename__ = "sources"
    __table_args__ = (CheckConstraint(_in("kind", SOURCE_KINDS), name="kind_allowed"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(String(16))
    adapter: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(200))
    config: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    enabled: Mapped[bool] = mapped_column(server_default=text("true"))
    attribution: Mapped[str | None] = mapped_column(Text)


class RawDocument(Base):
    __tablename__ = "raw_documents"
    __table_args__ = (
        Index("uq_raw_documents_source_hash", "source_id", "content_hash", unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sources.id"))
    external_id: Mapped[str | None] = mapped_column(String(200))
    url: Mapped[str | None] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    fetched_at: Mapped[datetime]
    payload: Mapped[dict] = mapped_column(JSONB)


class Company(TimestampMixin, Base):
    __tablename__ = "companies"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(300))
    name_normalized: Mapped[str] = mapped_column(String(300), unique=True)


class CompanyAlias(Base):
    """Manual equivalences the normalizer cannot infer (e.g. a brand vs. its legal name)."""

    __tablename__ = "company_aliases"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    alias_normalized: Mapped[str] = mapped_column(String(300), unique=True)


class JobPosting(TimestampMixin, Base):
    __tablename__ = "job_postings"
    __table_args__ = (
        CheckConstraint(_in("work_mode", WORK_MODES), name="work_mode_allowed"),
        CheckConstraint(_in("apply_channel", APPLY_CHANNELS), name="apply_channel_allowed"),
        CheckConstraint(_in("date_confidence", DATE_CONFIDENCES), name="date_confidence_allowed"),
        CheckConstraint(_in("date_source", DATE_SOURCES), name="date_source_allowed"),
        CheckConstraint(_in("status", POSTING_STATUSES), name="status_allowed"),
        CheckConstraint(_in("link_status", LINK_STATUSES), name="link_status_allowed"),
        Index("ix_job_postings_link_key", "link_key"),
        Index("ix_job_postings_fingerprint", "fingerprint"),
        Index("ix_job_postings_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sources.id"))
    company_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("companies.id"))
    company_name_raw: Mapped[str | None] = mapped_column(String(300))

    title: Mapped[str] = mapped_column(String(300))
    title_normalized: Mapped[str] = mapped_column(String(300))
    seniority: Mapped[str | None] = mapped_column(String(32))
    location: Mapped[str | None] = mapped_column(String(300))
    location_normalized: Mapped[str | None] = mapped_column(String(300))
    work_mode: Mapped[str] = mapped_column(String(16), server_default="unknown")
    employment_type: Mapped[str | None] = mapped_column(String(64))
    description: Mapped[str] = mapped_column(Text)

    salary_min: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    salary_max: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    salary_currency: Mapped[str | None] = mapped_column(String(3))
    salary_period: Mapped[str | None] = mapped_column(String(16))

    canonical_url: Mapped[str | None] = mapped_column(Text)
    link_key: Mapped[str | None] = mapped_column(Text)
    fingerprint: Mapped[str] = mapped_column(String(64))
    content_hash: Mapped[str] = mapped_column(String(64))

    apply_channel: Mapped[str] = mapped_column(String(16), server_default="unknown")
    apply_url: Mapped[str | None] = mapped_column(Text)
    apply_email: Mapped[str | None] = mapped_column(String(320))

    posted_at: Mapped[datetime | None]
    source_updated_at: Mapped[datetime | None]
    reposted_at: Mapped[datetime | None]
    first_discovered_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]
    closed_at: Mapped[datetime | None]
    date_confidence: Mapped[str] = mapped_column(String(16))
    date_source: Mapped[str] = mapped_column(String(16))

    status: Mapped[str] = mapped_column(String(16), server_default="open")
    link_status: Mapped[str] = mapped_column(String(16), server_default="unchecked")
    missing_snapshot_count: Mapped[int] = mapped_column(server_default=text("0"))
    link_checked_at: Mapped[datetime | None]

    company: Mapped["Company | None"] = relationship(lazy="joined")
    source: Mapped["Source"] = relationship(lazy="joined")


class JobSighting(Base):
    __tablename__ = "job_sightings"
    __table_args__ = (
        CheckConstraint(_in("change", SIGHTING_CHANGES), name="change_allowed"),
        CheckConstraint(
            f"matched_by IS NULL OR {_in('matched_by', MATCHED_BY)}", name="matched_by_allowed"
        ),
        Index("ix_job_sightings_source_external", "source_id", "external_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_posting_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("job_postings.id", ondelete="CASCADE"), index=True
    )
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sources.id"))
    raw_document_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("raw_documents.id"))
    search_run_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("search_runs.id", ondelete="SET NULL")
    )
    external_id: Mapped[str | None] = mapped_column(String(200))
    source_url: Mapped[str | None] = mapped_column(Text)
    seen_at: Mapped[datetime]
    change: Mapped[str] = mapped_column(String(16))
    matched_by: Mapped[str | None] = mapped_column(String(16))

    source: Mapped["Source"] = relationship(lazy="joined")


class PostingDiscard(Base):
    __tablename__ = "posting_discards"
    __table_args__ = (
        CheckConstraint(_in("reason", DISCARD_REASONS), name="reason_allowed"),
        CheckConstraint(_in("reverted_by", REVERTED_BY), name="reverted_by_allowed"),
        # At most one active (not reverted) discard per posting.
        Index(
            "uq_posting_discards_active",
            "job_posting_id",
            unique=True,
            postgresql_where=text("reverted_at IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_posting_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("job_postings.id", ondelete="CASCADE"), index=True
    )
    reason: Mapped[str] = mapped_column(String(32))
    detail: Mapped[str | None] = mapped_column(Text)
    rule_ref: Mapped[str | None] = mapped_column(String(64))
    discarded_at: Mapped[datetime]
    reverted_at: Mapped[datetime | None]
    # Who undid it: "rule" (the condition stopped applying) or "user" (an explicit restore,
    # which rules must respect and never repeat).
    reverted_by: Mapped[str | None] = mapped_column(String(8))


class SourceSyncState(Base):
    """Cursor of the incremental search: it only moves forward when the source succeeds."""

    __tablename__ = "source_sync_state"

    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), primary_key=True
    )
    last_success_window_end: Mapped[datetime | None]
    last_attempt_at: Mapped[datetime | None]
    last_success_at: Mapped[datetime | None]
    consecutive_failures: Mapped[int] = mapped_column(server_default=text("0"))
    last_error: Mapped[str | None] = mapped_column(Text)


class SearchRun(TimestampMixin, Base):
    __tablename__ = "search_runs"
    __table_args__ = (
        CheckConstraint(_in("mode", RUN_MODES), name="mode_allowed"),
        CheckConstraint(_in("trigger", RUN_TRIGGERS), name="trigger_allowed"),
        CheckConstraint(_in("status", RUN_STATUSES), name="status_allowed"),
        # Mutual exclusion at the database level: at most one queued/running search.
        Index(
            "uq_search_runs_single_active",
            text("(true)"),
            unique=True,
            postgresql_where=text("status IN ('queued', 'running')"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trigger: Mapped[str] = mapped_column(String(16))
    mode: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16))
    custom_from: Mapped[datetime | None]
    custom_to: Mapped[datetime | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    heartbeat_at: Mapped[datetime | None]
    totals: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    error_summary: Mapped[str | None] = mapped_column(Text)

    sources: Mapped[list["SearchRunSource"]] = relationship(
        order_by="SearchRunSource.position", lazy="selectin"
    )


class SearchRunSource(Base):
    __tablename__ = "search_run_sources"
    __table_args__ = (CheckConstraint(_in("status", RUN_SOURCE_STATUSES), name="status_allowed"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    search_run_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("search_runs.id", ondelete="CASCADE"), index=True
    )
    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"))
    position: Mapped[int]
    status: Mapped[str] = mapped_column(String(16), server_default="pending")
    window_start: Mapped[datetime]
    window_end: Mapped[datetime]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]
    attempts: Mapped[int] = mapped_column(server_default=text("0"))
    api_calls: Mapped[int] = mapped_column(server_default=text("0"))
    fetched: Mapped[int] = mapped_column(server_default=text("0"))
    out_of_window: Mapped[int] = mapped_column(server_default=text("0"))
    new_postings: Mapped[int] = mapped_column(server_default=text("0"))
    updated: Mapped[int] = mapped_column(server_default=text("0"))
    reposted: Mapped[int] = mapped_column(server_default=text("0"))
    duplicates: Mapped[int] = mapped_column(server_default=text("0"))
    discarded: Mapped[int] = mapped_column(server_default=text("0"))
    unconfirmed_date: Mapped[int] = mapped_column(server_default=text("0"))
    closed: Mapped[int] = mapped_column(server_default=text("0"))
    errors: Mapped[int] = mapped_column(server_default=text("0"))
    duration_ms: Mapped[int | None]
    error: Mapped[str | None] = mapped_column(Text)

    source: Mapped["Source"] = relationship(lazy="joined")
