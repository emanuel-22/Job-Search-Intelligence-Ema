"""Dashboard REST endpoints, read-only (plus writing a report file under data/private).

- `GET /api/v1/opportunities`: postings with their evaluation and candidacy status, filtered,
  sorted and paged in the database.
- `GET /api/v1/opportunities/export.csv`: the same filtered list (every page) as CSV.
- `GET /api/v1/opportunities/summary`: open postings by priority and the last search.
- `GET /api/v1/reports/searches/{run_id}`: the HTML report of a search, to view it.
- `POST /api/v1/reports/searches/{run_id}`: write that report to `data/private/reports/`.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse, Response
from sqlalchemy.orm import Session

from app.db import get_session
from app.modules.dashboard.reports import ReportService
from app.modules.dashboard.schemas import (
    DashboardSummaryOut,
    OpportunityFilters,
    OpportunityListOut,
    PriorityFilter,
    ReportSavedOut,
    SortOrder,
)
from app.modules.dashboard.service import DashboardService
from app.modules.discovery.schemas import PostingView, WorkMode
from app.modules.tracker.states import ApplicationStatus

router = APIRouter(prefix="/api/v1/opportunities", tags=["dashboard"])
reports_router = APIRouter(prefix="/api/v1/reports", tags=["dashboard"])

# The report embeds third-party text: even if something slipped through escaping, the browser
# must not run scripts, load resources or submit forms from it. Only inline styles are allowed.
REPORT_CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; img-src 'none'; "
    "form-action 'none'; base-uri 'none'; frame-ancestors 'none'"
)


def get_service(session: Annotated[Session, Depends(get_session)]) -> DashboardService:
    return DashboardService(session)


def get_reports(session: Annotated[Session, Depends(get_session)]) -> ReportService:
    return ReportService(session)


Service = Annotated[DashboardService, Depends(get_service)]
Reports = Annotated[ReportService, Depends(get_reports)]


def get_filters(
    q: Annotated[str | None, Query(max_length=200)] = None,
    work_mode: Annotated[list[WorkMode] | None, Query()] = None,
    priority: Annotated[list[PriorityFilter] | None, Query()] = None,
    min_score: Annotated[int | None, Query(ge=0, le=100)] = None,
    source: Annotated[str | None, Query(max_length=100)] = None,
    run: Annotated[uuid.UUID | None, Query(description="Only what this search brought.")] = None,
    application: Annotated[
        list[ApplicationStatus] | None, Query(description="Candidacy status ('new': none).")
    ] = None,
) -> OpportunityFilters:
    return OpportunityFilters(
        query=(q.strip() or None) if q else None,
        work_modes=work_mode or [],
        priorities=priority or [],
        min_score=min_score,
        source=source or None,
        run_id=run,
        application_statuses=application or [],
    )


Filters = Annotated[OpportunityFilters, Depends(get_filters)]


@router.get("", response_model=OpportunityListOut)
def list_opportunities(
    service: Service,
    filters: Filters,
    view: PostingView = "active",
    sort: SortOrder = "recent",
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> OpportunityListOut:
    return service.opportunities(view, filters, sort, limit, offset)


@router.get("/export.csv", response_class=Response)
def export_opportunities(
    reports: Reports,
    filters: Filters,
    view: PostingView = "active",
    sort: SortOrder = "recent",
) -> Response:
    return Response(
        content=reports.opportunities_csv(view, filters, sort),
        media_type="text/csv; charset=utf-8",
        headers={"content-disposition": 'attachment; filename="vacantes.csv"'},
    )


@router.get("/summary", response_model=DashboardSummaryOut)
def get_summary(service: Service) -> DashboardSummaryOut:
    return service.summary()


@reports_router.get("/searches/{run_id}", response_class=HTMLResponse)
def view_search_report(run_id: uuid.UUID, reports: Reports) -> HTMLResponse:
    return HTMLResponse(
        reports.search_report(run_id),
        headers={"content-security-policy": REPORT_CSP, "x-content-type-options": "nosniff"},
    )


@reports_router.post("/searches/{run_id}", response_model=ReportSavedOut)
def save_search_report(run_id: uuid.UUID, reports: Reports) -> ReportSavedOut:
    return reports.save_search_report(run_id)
