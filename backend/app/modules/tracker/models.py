"""Application Tracker persistence (see docs/DATA_MODEL.md, "Application Tracker").

- `applications`: my candidacy for one posting (at most one per posting); created by the first
  event. `status` is the current state, a copy of the last event's `to_status`.
- `application_events`: the append-only history: changes, notes and corrections.
"""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.modules.tracker.states import APPLICATION_STATUSES, EVENT_KINDS


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (
        # "new" is implicit (no row), so it is never stored as the current status.
        CheckConstraint(
            _in("status", tuple(s for s in APPLICATION_STATUSES if s != "new")),
            name="status_allowed",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_posting_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("job_postings.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[str] = mapped_column(String(32), index=True)
    applied_at: Mapped[datetime | None]
    # Key of the CV base used (profile `cv_documents.key`); a key, not a FK, so re-importing
    # the profile does not break the history.
    cv_used_key: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]

    events: Mapped[list["ApplicationEvent"]] = relationship(
        order_by="ApplicationEvent.position",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class ApplicationEvent(Base):
    __tablename__ = "application_events"
    __table_args__ = (
        CheckConstraint(_in("from_status", APPLICATION_STATUSES), name="from_status_allowed"),
        CheckConstraint(_in("to_status", APPLICATION_STATUSES), name="to_status_allowed"),
        CheckConstraint(_in("kind", EVENT_KINDS), name="kind_allowed"),
        UniqueConstraint("application_id", "position", name="uq_application_events_position"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    application_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("applications.id", ondelete="CASCADE")
    )
    # 1, 2, 3... per application: the order of the history (two events may share a timestamp).
    position: Mapped[int]
    kind: Mapped[str] = mapped_column(String(16))
    from_status: Mapped[str] = mapped_column(String(32))
    to_status: Mapped[str] = mapped_column(String(32))
    note: Mapped[str | None] = mapped_column(Text)
    # When it happened (the owner may record it later, e.g. "me postulé el lunes")...
    occurred_at: Mapped[datetime]
    # ...and when it was recorded.
    recorded_at: Mapped[datetime]
