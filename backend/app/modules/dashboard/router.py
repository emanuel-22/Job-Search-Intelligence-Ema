"""Dashboard REST endpoints (`/api/v1/opportunities`), read-only.

- `GET /`: postings with their evaluation, filtered, sorted and paged in the database.
- `GET /summary`: open postings by priority and what the last search brought.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_session
from app.modules.dashboard.schemas import (
    DashboardSummaryOut,
    OpportunityFilters,
    OpportunityListOut,
    PriorityFilter,
    SortOrder,
)
from app.modules.dashboard.service import DashboardService
from app.modules.discovery.schemas import PostingView, WorkMode

router = APIRouter(prefix="/api/v1/opportunities", tags=["dashboard"])


def get_service(session: Annotated[Session, Depends(get_session)]) -> DashboardService:
    return DashboardService(session)


Service = Annotated[DashboardService, Depends(get_service)]


@router.get("", response_model=OpportunityListOut)
def list_opportunities(
    service: Service,
    view: PostingView = "active",
    q: Annotated[str | None, Query(max_length=200)] = None,
    work_mode: Annotated[list[WorkMode] | None, Query()] = None,
    priority: Annotated[list[PriorityFilter] | None, Query()] = None,
    min_score: Annotated[int | None, Query(ge=0, le=100)] = None,
    source: Annotated[str | None, Query(max_length=100)] = None,
    run: Annotated[uuid.UUID | None, Query(description="Only what this search brought.")] = None,
    sort: SortOrder = "recent",
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> OpportunityListOut:
    filters = OpportunityFilters(
        query=(q.strip() or None) if q else None,
        work_modes=work_mode or [],
        priorities=priority or [],
        min_score=min_score,
        source=source or None,
        run_id=run,
    )
    return service.opportunities(view, filters, sort, limit, offset)


@router.get("/summary", response_model=DashboardSummaryOut)
def get_summary(service: Service) -> DashboardSummaryOut:
    return service.summary()
