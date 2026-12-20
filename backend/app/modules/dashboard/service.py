"""Dashboard use cases: the opportunities list and the summary of the last search.

Read-only. Scores are shown as stored; the UI asks matching to evaluate pending postings
before it loads the list, so they are normally current (`evaluation.current` says so).
"""

from sqlalchemy.orm import Session

from app.core.clock import Clock, SystemClock
from app.core.errors import ConflictError
from app.modules.dashboard.repository import DashboardRepository
from app.modules.dashboard.schemas import (
    DashboardSummaryOut,
    LastRunOut,
    OpportunityFilters,
    OpportunityListOut,
    OpportunityOut,
    SortOrder,
)
from app.modules.discovery.repository import DiscoveryRepository
from app.modules.discovery.schemas import PostingView
from app.modules.discovery.search import run_out
from app.modules.discovery.service import posting_summary
from app.modules.matching.service import MatchingService, ProfileContext
from app.modules.tracker.service import TrackerService


class DashboardService:
    def __init__(
        self,
        session: Session,
        clock: Clock | None = None,
        matching: MatchingService | None = None,
    ) -> None:
        self.session = session
        self.repo = DashboardRepository(session)
        self.matching = matching or MatchingService(session, clock=clock or SystemClock())

    def opportunities(
        self,
        view: PostingView = "active",
        filters: OpportunityFilters | None = None,
        sort: SortOrder = "recent",
        limit: int = 25,
        offset: int = 0,
    ) -> OpportunityListOut:
        filters = filters or OpportunityFilters()
        rows, total = self.repo.opportunities(view, filters, sort, limit, offset)
        ids = [p.id for p, _ in rows]
        reasons = DiscoveryRepository(self.session).active_discard_reasons(ids)
        statuses = TrackerService(self.session).statuses_for(ids)
        ctx = self._context() if any(ev for _, ev in rows) else None
        return OpportunityListOut(
            items=[
                OpportunityOut(
                    posting=posting_summary(p, reasons.get(p.id)),
                    evaluation=self.matching.score_out(ev, p, ctx) if ev else None,
                    application_status=statuses[p.id],
                )
                for p, ev in rows
            ],
            total=total,
            counts=self.repo.counts(filters),
            limit=limit,
            offset=offset,
        )

    def summary(self) -> DashboardSummaryOut:
        open_by_priority = self.repo.open_by_priority()
        run = self.repo.last_finished_run()
        last_run = None
        if run is not None:
            out = run_out(run)
            last_run = LastRunOut(
                id=out.id,
                status=out.status,
                created_at=out.created_at,
                finished_at=out.finished_at,
                new_postings=out.totals.get("new_postings", 0),
                open_by_priority=self.repo.open_by_priority(run.id),
            )
        return DashboardSummaryOut(
            last_run=last_run,
            open_by_priority=open_by_priority,
            open_total=sum(open_by_priority.values()),
        )

    def _context(self) -> ProfileContext | None:
        try:
            return self.matching.context()
        except ConflictError:  # evaluations without a profile: shown, flagged as not current
            return None
