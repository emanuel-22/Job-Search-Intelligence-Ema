"""Application Tracker REST endpoints (`/api/v1/applications`).

- `GET ""`: recorded candidacies (optionally by status) with counts per status.
- `GET /{posting_id}`: the candidacy of a posting (`new` with no events if nothing recorded).
- `POST /{posting_id}/events`: record a change, a note or a correction.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db import get_session
from app.modules.tracker.schemas import ApplicationEventIn, ApplicationListOut, ApplicationOut
from app.modules.tracker.service import TrackerService
from app.modules.tracker.states import ApplicationStatus

router = APIRouter(prefix="/api/v1/applications", tags=["tracker"])


def get_service(session: Annotated[Session, Depends(get_session)]) -> TrackerService:
    return TrackerService(session)


Service = Annotated[TrackerService, Depends(get_service)]


@router.get("", response_model=ApplicationListOut)
def list_applications(
    service: Service, status: Annotated[list[ApplicationStatus] | None, Query()] = None
) -> ApplicationListOut:
    return service.list_applications(status)


@router.get("/{posting_id}", response_model=ApplicationOut)
def get_application(posting_id: uuid.UUID, service: Service) -> ApplicationOut:
    return service.get(posting_id)


@router.post("/{posting_id}/events", response_model=ApplicationOut)
def record_event(
    posting_id: uuid.UUID, body: ApplicationEventIn, service: Service
) -> ApplicationOut:
    return service.record(posting_id, body)
