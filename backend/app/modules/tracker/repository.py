"""Application Tracker queries."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.discovery.models import JobPosting
from app.modules.tracker.models import Application


class TrackerRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def add(self, entity: object) -> None:
        self.session.add(entity)

    def get(self, posting_id: uuid.UUID) -> Application | None:
        return self.session.scalar(
            select(Application).where(Application.job_posting_id == posting_id)
        )

    def by_postings(self, posting_ids: list[uuid.UUID]) -> dict[uuid.UUID, Application]:
        if not posting_ids:
            return {}
        rows = self.session.scalars(
            select(Application).where(Application.job_posting_id.in_(posting_ids))
        )
        return {a.job_posting_id: a for a in rows}

    def list_with_postings(
        self, statuses: list[str] | None
    ) -> list[tuple[Application, JobPosting]]:
        """Recorded candidacies, most recently changed first."""
        stmt = select(Application, JobPosting).join(
            JobPosting, JobPosting.id == Application.job_posting_id
        )
        if statuses:
            stmt = stmt.where(Application.status.in_(statuses))
        stmt = stmt.order_by(Application.updated_at.desc(), Application.id)
        return [(a, p) for a, p in self.session.execute(stmt).tuples()]

    def count_by_status(self) -> dict[str, int]:
        stmt = select(Application.status, func.count()).group_by(Application.status)
        return {status: count for status, count in self.session.execute(stmt).tuples()}
