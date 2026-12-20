"""Matching data access (SQLAlchemy 2.0 select style). No business rules here."""

import uuid

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from app.modules.discovery.models import JobPosting, PostingDiscard
from app.modules.matching.models import Evaluation

MATCHING_RULE_PREFIX = "matching:"


class MatchingRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, posting_id: uuid.UUID) -> Evaluation | None:
        return self.session.scalar(
            select(Evaluation).where(Evaluation.job_posting_id == posting_id)
        )

    def by_postings(self, posting_ids: list[uuid.UUID]) -> dict[uuid.UUID, Evaluation]:
        if not posting_ids:
            return {}
        rows = self.session.scalars(
            select(Evaluation).where(Evaluation.job_posting_id.in_(posting_ids))
        )
        return {e.job_posting_id: e for e in rows}

    def candidates(self, posting_ids: list[uuid.UUID] | None) -> list[JobPosting]:
        """Postings matching evaluates: open ones, plus those discarded by matching's own
        filters (they are re-checked in case the preferences changed)."""
        own_discard = (
            select(PostingDiscard.job_posting_id)
            .where(
                PostingDiscard.reverted_at.is_(None),
                PostingDiscard.rule_ref.startswith(MATCHING_RULE_PREFIX),
            )
            .scalar_subquery()
        )
        query = select(JobPosting).where(
            or_(
                JobPosting.status == "open",
                and_(JobPosting.status == "discarded", JobPosting.id.in_(own_discard)),
            )
        )
        if posting_ids is not None:
            query = query.where(JobPosting.id.in_(posting_ids))
        return list(self.session.scalars(query.order_by(JobPosting.first_discovered_at)))

    def replace(self, evaluation: Evaluation) -> None:
        """Keep one evaluation per posting: drop the previous one (and its requirements)."""
        self.session.execute(
            delete(Evaluation).where(Evaluation.job_posting_id == evaluation.job_posting_id)
        )
        self.session.add(evaluation)
        self.session.flush()

    def ranking(self, limit: int, offset: int) -> tuple[list[tuple[JobPosting, Evaluation]], int]:
        """Open postings with an evaluation, best score first (unscored last)."""
        base = (
            select(JobPosting, Evaluation)
            .join(Evaluation, Evaluation.job_posting_id == JobPosting.id)
            .where(JobPosting.status == "open")
        )
        total = self.session.scalar(select(func.count()).select_from(base.subquery())) or 0
        rows = self.session.execute(
            base.order_by(
                Evaluation.score.desc().nulls_last(),
                JobPosting.posted_at.desc().nulls_last(),
                JobPosting.id,
            )
            .limit(limit)
            .offset(offset)
        )
        return [(p, e) for p, e in rows.tuples()], total
