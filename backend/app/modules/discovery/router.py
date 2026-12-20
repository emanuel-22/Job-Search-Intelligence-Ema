"""Discovery REST endpoints: manual import, posting list/detail, discard and restore."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.db import get_session
from app.modules.discovery.schemas import (
    DiscardIn,
    IngestResultOut,
    ManualBatchIn,
    ManualImportIn,
    PostingDetailOut,
    PostingListOut,
    PostingView,
)
from app.modules.discovery.service import DiscoveryService, IngestResult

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
