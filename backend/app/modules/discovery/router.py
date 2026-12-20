"""Discovery REST endpoints.

- `/api/v1/postings`: manual import, list/detail, discard and restore.
- `/api/v1/search-runs`: start an on-demand search (202, runs in the background) and poll it.
- `/api/v1/sources`: the watchlist (boards and searches the search reads).
"""

import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.modules.discovery.runner import execute_run
from app.modules.discovery.schemas import (
    DiscardIn,
    IngestResultOut,
    ManualBatchIn,
    ManualImportIn,
    PostingDetailOut,
    PostingListOut,
    PostingView,
    SearchRunIn,
    SearchRunOut,
    SourceCreateIn,
    SourceOut,
    SourceUpdateIn,
)
from app.modules.discovery.search import SearchService
from app.modules.discovery.service import DiscoveryService, IngestResult
from app.modules.discovery.sources import SourceService

router = APIRouter(prefix="/api/v1/postings", tags=["discovery"])


def get_service(session: Annotated[Session, Depends(get_session)]) -> DiscoveryService:
    return DiscoveryService(session)


Service = Annotated[DiscoveryService, Depends(get_service)]


def _out(result: IngestResult) -> IngestResultOut:
    return IngestResultOut(
        posting_id=result.posting_id,
        outcome=result.outcome,
        matched_by=result.matched_by,
        discard_reason=result.discard_reason,
        title=result.title,
    )


@router.post("/import", response_model=IngestResultOut, status_code=status.HTTP_201_CREATED)
def import_posting(body: ManualImportIn, service: Service) -> IngestResultOut:
    return _out(service.import_manual(body))


@router.post(
    "/import-batch", response_model=list[IngestResultOut], status_code=status.HTTP_201_CREATED
)
def import_batch(body: ManualBatchIn, service: Service) -> list[IngestResultOut]:
    return [_out(r) for r in service.import_batch(body.items)]


@router.get("", response_model=PostingListOut)
def list_postings(
    service: Service,
    view: PostingView = "active",
    q: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> PostingListOut:
    return service.list_postings(view, q, limit, offset)


@router.get("/{posting_id}", response_model=PostingDetailOut)
def get_posting(posting_id: uuid.UUID, service: Service) -> PostingDetailOut:
    return service.get_posting(posting_id)


@router.post("/{posting_id}/discard", response_model=PostingDetailOut)
def discard_posting(
    posting_id: uuid.UUID, service: Service, body: DiscardIn | None = None
) -> PostingDetailOut:
    return service.discard(posting_id, body.detail if body else None)


@router.post("/{posting_id}/restore", response_model=PostingDetailOut)
def restore_posting(posting_id: uuid.UUID, service: Service) -> PostingDetailOut:
    return service.restore(posting_id)


# --- search runs ----------------------------------------------------------------------------

search_router = APIRouter(prefix="/api/v1/search-runs", tags=["search"])
Launcher = Callable[[BackgroundTasks, uuid.UUID], None]


def get_search_service(session: Annotated[Session, Depends(get_session)]) -> SearchService:
    return SearchService(session)


def get_launcher() -> Launcher:
    """How a created run gets executed. Tests override it to run synchronously or not at all."""

    def launch(tasks: BackgroundTasks, run_id: uuid.UUID) -> None:
        tasks.add_task(execute_run, run_id)

    return launch


Searches = Annotated[SearchService, Depends(get_search_service)]


@search_router.post("", response_model=SearchRunOut, status_code=status.HTTP_202_ACCEPTED)
def start_search(
    body: SearchRunIn,
    searches: Searches,
    tasks: BackgroundTasks,
    launch: Annotated[Launcher, Depends(get_launcher)],
) -> SearchRunOut:
    run = searches.start(body)
    launch(tasks, run.id)
    return run


@search_router.get("", response_model=list[SearchRunOut])
def list_searches(
    searches: Searches, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> list[SearchRunOut]:
    return searches.list_runs(limit)


@search_router.get("/{run_id}", response_model=SearchRunOut)
def get_search(run_id: uuid.UUID, searches: Searches) -> SearchRunOut:
    return searches.get(run_id)


# --- sources (watchlist) --------------------------------------------------------------------

sources_router = APIRouter(prefix="/api/v1/sources", tags=["sources"])


def get_source_service(session: Annotated[Session, Depends(get_session)]) -> SourceService:
    return SourceService(session)


Sources = Annotated[SourceService, Depends(get_source_service)]


@sources_router.get("", response_model=list[SourceOut])
def list_sources(sources: Sources) -> list[SourceOut]:
    return sources.list()


@sources_router.post("", response_model=SourceOut, status_code=status.HTTP_201_CREATED)
def add_source(body: SourceCreateIn, sources: Sources) -> SourceOut:
    return sources.add(body)


@sources_router.post("/seed-examples", response_model=list[SourceOut])
def seed_example_sources(sources: Sources) -> list[SourceOut]:
    sources.seed_examples()
    return sources.list()


@sources_router.patch("/{key}", response_model=SourceOut)
def update_source(key: str, body: SourceUpdateIn, sources: Sources) -> SourceOut:
    return sources.update(key, body)


@sources_router.delete("/{key}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(key: str, sources: Sources) -> Response:
    sources.delete(key)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
