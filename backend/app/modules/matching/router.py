"""Matching REST endpoints (`/api/v1/matching`).

- `POST /evaluate`: evaluate pending postings (or the given ones); cheap and idempotent.
- `GET /postings/{id}`: the evaluation of a posting with its breakdown (null if none yet).
- `GET /scores?ids=`: compact scores for a list of postings (badges in the list view).
- `GET /ranking`: open postings ordered by estimated compatibility.
- `POST /assisted/export` / `POST /assisted/import`: the assisted provider (ADR-0017).
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_session
from app.modules.matching.assisted import AssistedService
from app.modules.matching.schemas import (
    AssistedExportIn,
    AssistedImportIn,
    AssistedImportOut,
    AssistedPackageOut,
    EvaluateIn,
    EvaluateSummaryOut,
    EvaluationOut,
    RankingOut,
    ScoreOut,
)
from app.modules.matching.service import MatchingService

router = APIRouter(prefix="/api/v1/matching", tags=["matching"])


def get_service(session: Annotated[Session, Depends(get_session)]) -> MatchingService:
    return MatchingService(session)


Service = Annotated[MatchingService, Depends(get_service)]


@router.post("/evaluate", response_model=EvaluateSummaryOut)
def evaluate(service: Service, body: EvaluateIn | None = None) -> EvaluateSummaryOut:
    body = body or EvaluateIn()
    return service.evaluate_pending(force=body.force, posting_ids=body.posting_ids)


@router.get("/postings/{posting_id}", response_model=EvaluationOut | None)
def get_evaluation(posting_id: uuid.UUID, service: Service) -> EvaluationOut | None:
    return service.get(posting_id)


@router.get("/scores", response_model=list[ScoreOut])
def get_scores(
    service: Service, ids: Annotated[list[uuid.UUID], Query(max_length=200)]
) -> list[ScoreOut]:
    return service.scores(ids)


@router.get("/ranking", response_model=RankingOut)
def get_ranking(
    service: Service,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> RankingOut:
    return service.ranking(limit, offset)


@router.post("/assisted/export", response_model=AssistedPackageOut)
def assisted_export(body: AssistedExportIn, service: Service) -> AssistedPackageOut:
    return AssistedService(service).export(body)


@router.post("/assisted/import", response_model=AssistedImportOut)
def assisted_import(body: AssistedImportIn, service: Service) -> AssistedImportOut:
    return AssistedService(service).import_response(body)
