"""Discovery data access (SQLAlchemy 2.0 select style). No business rules here."""

import uuid

from sqlalchemy import Select, exists, func, or_, select
from sqlalchemy.orm import Session

from app.modules.discovery.models import (
    Company,
    CompanyAlias,
    JobPosting,
    JobSighting,
    PostingDiscard,
    RawDocument,
    Source,
)
from app.modules.discovery.schemas import PostingView

DISCARDED_STATUSES = ("discarded", "closed")


class DiscoveryRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, entity: object) -> None:
        self.session.add(entity)

    # --- sources and raw documents ---
    def get_source(self, key: str) -> Source | None:
        return self.session.scalar(select(Source).where(Source.key == key))

    def get_raw(self, source_id: uuid.UUID, content_hash: str) -> RawDocument | None:
        return self.session.scalar(
            select(RawDocument).where(
                RawDocument.source_id == source_id, RawDocument.content_hash == content_hash
            )
        )

    # --- companies ---
    def find_company(self, name_normalized: str) -> Company | None:
        alias = self.session.scalar(
            select(Company)
            .join(CompanyAlias, CompanyAlias.company_id == Company.id)
            .where(CompanyAlias.alias_normalized == name_normalized)
        )
        return alias or self.session.scalar(
            select(Company).where(Company.name_normalized == name_normalized)
        )

    # --- matching (dedup order: external id, link, fingerprint) ---
    def find_by_external_id(self, source_id: uuid.UUID, external_id: str) -> JobPosting | None:
        return self.session.scalar(
            select(JobPosting)
            .join(JobSighting, JobSighting.job_posting_id == JobPosting.id)
            .where(JobSighting.source_id == source_id, JobSighting.external_id == external_id)
            .limit(1)
        )

    def find_by_link_key(self, link_key: str) -> JobPosting | None:
        return self.session.scalar(
            select(JobPosting).where(JobPosting.link_key == link_key).limit(1)
        )

    def find_by_fingerprint(self, value: str) -> JobPosting | None:
        return self.session.scalar(
            select(JobPosting)
            .where(JobPosting.fingerprint == value)
            .order_by(JobPosting.first_discovered_at.desc())
            .limit(1)
        )

    def has_other_external_id(
        self, posting_id: uuid.UUID, source_id: uuid.UUID, external_id: str
    ) -> bool:
        """True if the posting was already seen in this source under another id."""
        return bool(
            self.session.scalar(
                select(
                    exists().where(
                        JobSighting.job_posting_id == posting_id,
                        JobSighting.source_id == source_id,
                        JobSighting.external_id.is_not(None),
                        JobSighting.external_id != external_id,
                    )
                )
            )
        )

    def find_by_content_hash(self, value: str) -> JobPosting | None:
        return self.session.scalar(
            select(JobPosting).where(JobPosting.content_hash == value).limit(1)
        )

    # --- postings ---
    def get_posting(self, posting_id: uuid.UUID) -> JobPosting | None:
        return self.session.get(JobPosting, posting_id)

    def list_sightings(self, posting_id: uuid.UUID) -> list[JobSighting]:
        return list(
            self.session.scalars(
                select(JobSighting)
                .where(JobSighting.job_posting_id == posting_id)
                .order_by(JobSighting.seen_at)
            )
        )

    def list_discards(self, posting_id: uuid.UUID) -> list[PostingDiscard]:
        return list(
            self.session.scalars(
                select(PostingDiscard)
                .where(PostingDiscard.job_posting_id == posting_id)
                .order_by(PostingDiscard.discarded_at)
            )
        )

    def user_reverted(self, posting_id: uuid.UUID, reason: str, rule_ref: str) -> bool:
        return bool(
            self.session.scalar(
                select(
                    exists().where(
                        PostingDiscard.job_posting_id == posting_id,
                        PostingDiscard.reason == reason,
                        PostingDiscard.rule_ref == rule_ref,
                        PostingDiscard.reverted_by == "user",
                    )
                )
            )
        )

    def active_discard(self, posting_id: uuid.UUID) -> PostingDiscard | None:
        return self.session.scalar(
            select(PostingDiscard).where(
                PostingDiscard.job_posting_id == posting_id, PostingDiscard.reverted_at.is_(None)
            )
        )

    def active_discard_reasons(self, posting_ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
        if not posting_ids:
            return {}
        rows = self.session.execute(
            select(PostingDiscard.job_posting_id, PostingDiscard.reason).where(
                PostingDiscard.job_posting_id.in_(posting_ids), PostingDiscard.reverted_at.is_(None)
            )
        )
        return {posting_id: reason for posting_id, reason in rows}

    def list_postings(
        self, view: PostingView, query: str | None, limit: int, offset: int
    ) -> tuple[list[JobPosting], int]:
        stmt = apply_text_query(apply_view(select(JobPosting), view), query)
        total = self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        items = self.session.scalars(stmt.order_by(newest_first()).limit(limit).offset(offset))
        return list(items), total

    def count_by_view(self) -> dict[PostingView, int]:
        return {
            view: self.session.scalar(
                select(func.count()).select_from(apply_view(select(JobPosting), view).subquery())
            )
            or 0
            for view in POSTING_VIEWS
        }


# Query helpers shared with read-side modules (the dashboard, ADR-0019) so every listing
# applies the same definition of each view, text search and "most recent" order.
POSTING_VIEWS: tuple[PostingView, ...] = ("active", "unverified", "discarded")


def apply_view(stmt: Select, view: PostingView) -> Select:
    """Restrict a select over `JobPosting` to one tab of the postings list."""
    if view == "discarded":
        return stmt.where(JobPosting.status.in_(DISCARDED_STATUSES))
    stmt = stmt.where(JobPosting.status == "open")
    if view == "active":
        return stmt.where(JobPosting.date_confidence == "confirmed")
    return stmt.where(JobPosting.date_confidence != "confirmed")


def apply_text_query(stmt: Select, query: str | None) -> Select:
    """Case-insensitive match on the title or the company name as published."""
    if not query:
        return stmt
    pattern = f"%{query}%"
    return stmt.where(
        or_(JobPosting.title.ilike(pattern), JobPosting.company_name_raw.ilike(pattern))
    )


def newest_first():
    """Most recent publication first: reposted, then posted, then discovered."""
    return func.coalesce(
        JobPosting.reposted_at, JobPosting.posted_at, JobPosting.first_discovered_at
    ).desc()
