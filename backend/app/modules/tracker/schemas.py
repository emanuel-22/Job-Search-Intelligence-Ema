"""Application Tracker API contracts."""

import uuid
from datetime import datetime

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.modules.discovery.schemas import PostingSummaryOut
from app.modules.tracker.states import ApplicationStatus, EventKind


class StrictIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class ApplicationEventIn(StrictIn):
    """Record a change of status, a note (same status) or a correction."""

    status: ApplicationStatus = Field(
        description="Target status. The current one adds a note to the history."
    )
    note: str | None = Field(default=None, max_length=2000)
    occurred_at: AwareDatetime | None = Field(
        default=None, description="When it happened; defaults to now. Cannot be in the future."
    )
    cv_key: str | None = Field(
        default=None, max_length=64, description="CV base used (a key of the profile's CVs)."
    )
    correction: bool = Field(
        default=False,
        description="Fix a mistake: allows any status (except 'new'); marked as a correction.",
    )


class ApplicationEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    position: int
    kind: EventKind
    from_status: ApplicationStatus
    to_status: ApplicationStatus
    note: str | None
    occurred_at: datetime
    recorded_at: datetime


class ApplicationOut(BaseModel):
    """My candidacy for a posting. Without anything recorded it is `new` with no events."""

    posting_id: uuid.UUID
    status: ApplicationStatus
    applied_at: datetime | None
    cv_used_key: str | None
    updated_at: datetime | None
    allowed_next: list[ApplicationStatus]
    events: list[ApplicationEventOut]


class ApplicationListItemOut(BaseModel):
    posting: PostingSummaryOut
    application: ApplicationOut


class ApplicationListOut(BaseModel):
    items: list[ApplicationListItemOut]
    counts: dict[ApplicationStatus, int]
