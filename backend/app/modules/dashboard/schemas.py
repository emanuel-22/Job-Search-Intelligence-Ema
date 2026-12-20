"""Dashboard API contracts: the filtered opportunities list and the last-search summary."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.modules.discovery.schemas import PostingSummaryOut, PostingView, RunStatus, WorkMode
from app.modules.matching.schemas import Priority, ScoreOut
from app.modules.tracker.states import ApplicationStatus

SortOrder = Literal["recent", "fit"]
# "unscored": postings without an evaluation yet (no profile, or not evaluated).
PriorityFilter = Priority | Literal["unscored"]


@dataclass(frozen=True)
class OpportunityFilters:
    """Everything the list can be filtered by, besides the tab (`view`).

    Empty lists mean "no restriction". The counts per tab apply these same filters, so
    the tab badges always tell how many results each tab would show.
    """

    query: str | None = None
    work_modes: list[WorkMode] = field(default_factory=list)
    priorities: list[PriorityFilter] = field(default_factory=list)
    min_score: int | None = None
    source: str | None = None
    run_id: uuid.UUID | None = None
    # Candidacy status; "new" means nothing recorded yet.
    application_statuses: list[ApplicationStatus] = field(default_factory=list)


class OpportunityOut(BaseModel):
    posting: PostingSummaryOut
    evaluation: ScoreOut | None
    application_status: ApplicationStatus


class OpportunityListOut(BaseModel):
    items: list[OpportunityOut]
    total: int
    counts: dict[PostingView, int]
    limit: int
    offset: int


class LastRunOut(BaseModel):
    id: uuid.UUID
    status: RunStatus
    created_at: datetime
    finished_at: datetime | None
    new_postings: int
    # New or reposted postings of that run that are still open, by priority (incl. "unscored").
    open_by_priority: dict[str, int]


class DashboardSummaryOut(BaseModel):
    last_run: LastRunOut | None
    # Open postings by priority, all tabs except "Descartadas".
    open_by_priority: dict[str, int]
    open_total: int


class ReportSavedOut(BaseModel):
    filename: str
    # Relative to the project root, where the owner finds it (never an absolute server path).
    path: str
