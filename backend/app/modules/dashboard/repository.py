"""Dashboard queries: postings LEFT JOIN their current evaluation, filtered and paged in SQL.

Filtering and ordering happen in the database (not in the browser) so "best fit first" and
"priority high" are correct over every posting, not only over the page that was loaded.
"""

import uuid

from sqlalchemy import Select, exists, func, or_, select
from sqlalchemy.orm import Session

from app.modules.dashboard.schemas import OpportunityFilters, SortOrder
from app.modules.discovery.models import JobPosting, JobSighting, SearchRun, Source
from app.modules.discovery.repository import (
    POSTING_VIEWS,
    apply_text_query,
    apply_view,
    newest_first,
)
from app.modules.discovery.schemas import PostingView
from app.modules.matching.models import Evaluation
from app.modules.tracker.models import Application

# A run "brought" a posting when it saw it for the first time or as a repost.
NEW_CHANGES = ("new", "reposted")
FINISHED_RUN = ("succeeded", "partial", "failed", "interrupted")


class DashboardRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def opportunities(
        self,
        view: PostingView,
        filters: OpportunityFilters,
        sort: SortOrder,
        limit: int,
        offset: int,
    ) -> tuple[list[tuple[JobPosting, Evaluation | None]], int]:
        stmt = self._filtered(select(JobPosting, Evaluation), view, filters)
        total = self.session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        if sort == "fit":
            # Excluded postings have no score, so they sink with the unevaluated ones.
            order = (Evaluation.score.desc().nulls_last(), newest_first(), JobPosting.id)
        else:
            order = (newest_first(), JobPosting.id)
        rows = self.session.execute(stmt.order_by(*order).limit(limit).offset(offset))
        return [(p, e) for p, e in rows.tuples()], total

    def counts(self, filters: OpportunityFilters) -> dict[PostingView, int]:
        return {
            view: self.session.scalar(
                select(func.count()).select_from(
                    self._filtered(select(JobPosting.id), view, filters).subquery()
                )
            )
            or 0
            for view in POSTING_VIEWS
        }

    def open_by_priority(self, run_id: uuid.UUID | None = None) -> dict[str, int]:
        """Open postings (active + unverified) grouped by the priority of their evaluation."""
        priority = func.coalesce(Evaluation.priority, "unscored")
        stmt = (
            select(priority, func.count())
            .select_from(JobPosting)
            .outerjoin(Evaluation, Evaluation.job_posting_id == JobPosting.id)
            .where(JobPosting.status == "open")
            .group_by(priority)
        )
        if run_id is not None:
            stmt = stmt.where(_brought_by(run_id))
        return {key: count for key, count in self.session.execute(stmt).tuples()}

    def brought_by_run(self, run_id: uuid.UUID) -> list[tuple[JobPosting, Evaluation | None]]:
        """Every posting a search brought (new or reposted), whatever its status now."""
        stmt = (
            select(JobPosting, Evaluation)
            .outerjoin(Evaluation, Evaluation.job_posting_id == JobPosting.id)
            .where(_brought_by(run_id))
            .order_by(Evaluation.score.desc().nulls_last(), newest_first(), JobPosting.id)
        )
        return [(p, e) for p, e in self.session.execute(stmt).tuples()]

    def last_finished_run(self) -> SearchRun | None:
        return self.session.scalar(
            select(SearchRun)
            .where(SearchRun.status.in_(FINISHED_RUN))
            .order_by(SearchRun.created_at.desc())
            .limit(1)
        )

    def _filtered(self, stmt: Select, view: PostingView, f: OpportunityFilters) -> Select:
        stmt = (
            stmt.select_from(JobPosting)
            .outerjoin(Evaluation, Evaluation.job_posting_id == JobPosting.id)
            .outerjoin(Application, Application.job_posting_id == JobPosting.id)
        )
        stmt = apply_text_query(apply_view(stmt, view), f.query)
        if f.work_modes:
            stmt = stmt.where(JobPosting.work_mode.in_(f.work_modes))
        if f.priorities:
            named = [p for p in f.priorities if p != "unscored"]
            conditions = [Evaluation.priority.in_(named)] if named else []
            if "unscored" in f.priorities:
                conditions.append(Evaluation.id.is_(None))
            stmt = stmt.where(or_(*conditions))
        if f.min_score is not None:
            stmt = stmt.where(Evaluation.score >= f.min_score)
        if f.source:
            # Any source that saw the posting counts: a duplicate seen in two sources
            # shows up when filtering by either of them.
            stmt = stmt.where(
                exists().where(
                    JobSighting.job_posting_id == JobPosting.id,
                    JobSighting.source_id == Source.id,
                    Source.key == f.source,
                )
            )
        if f.run_id is not None:
            stmt = stmt.where(_brought_by(f.run_id))
        if f.application_statuses:
            recorded = [s for s in f.application_statuses if s != "new"]
            conditions = [Application.status.in_(recorded)] if recorded else []
            if "new" in f.application_statuses:
                conditions.append(Application.id.is_(None))
            stmt = stmt.where(or_(*conditions))
        return stmt


def _brought_by(run_id: uuid.UUID):
    return exists().where(
        JobSighting.job_posting_id == JobPosting.id,
        JobSighting.search_run_id == run_id,
        JobSighting.change.in_(NEW_CHANGES),
    )
