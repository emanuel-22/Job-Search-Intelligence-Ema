"""Career Intelligence REST endpoint (`/api/v1/intelligence`), read-only.

- `GET ""`: skills most asked for, recurring gaps, best-fitting roles and work modes, over the
  analyzed postings (open ones by default).
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_session
from app.modules.intelligence.schemas import IntelligenceOut, Scope
from app.modules.intelligence.service import IntelligenceService

router = APIRouter(prefix="/api/v1/intelligence", tags=["intelligence"])


def get_service(session: Annotated[Session, Depends(get_session)]) -> IntelligenceService:
    return IntelligenceService(session)


@router.get("", response_model=IntelligenceOut)
def get_intelligence(
    service: Annotated[IntelligenceService, Depends(get_service)],
    scope: Scope = "open",
    limit: Annotated[int, Query(ge=1, le=50)] = 15,
) -> IntelligenceOut:
    return service.summary(scope, limit)
