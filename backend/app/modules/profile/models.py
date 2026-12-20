"""Profile persistence (SQLAlchemy 2.0, typed `Mapped[]` style).

Design (see docs/DATA_MODEL.md): the profile is stored as a validated JSONB document with
immutable version snapshots. Sources and base CVs are separate tables because they are managed
individually (add/remove a link, register a CV file).
"""

import uuid
from datetime import datetime

from sqlalchemy import ARRAY, CheckConstraint, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), onupdate=func.now())


class Profile(TimestampMixin, Base):
    __tablename__ = "profiles"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    document: Mapped[dict] = mapped_column(JSONB)
    document_hash: Mapped[str] = mapped_column(String(64))
    current_version: Mapped[int]


class ProfileVersion(Base):
    __tablename__ = "profile_versions"
    __table_args__ = (UniqueConstraint("profile_id", "version"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    profile_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    version: Mapped[int]
    document: Mapped[dict] = mapped_column(JSONB)
    document_hash: Mapped[str] = mapped_column(String(64))
    change_note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class ProfileSource(TimestampMixin, Base):
    __tablename__ = "profile_sources"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('cv_file','linkedin_export','website','certificates_url',"
            "'platform_profile','other')",
            name="kind_allowed",
        ),
        CheckConstraint("(url IS NULL) <> (file_path IS NULL)", name="one_location"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(String(32))
    label: Mapped[str] = mapped_column(String(200))
    url: Mapped[str | None] = mapped_column(Text)
    file_path: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
    last_imported_at: Mapped[datetime | None]


class CVDocument(TimestampMixin, Base):
    __tablename__ = "cv_documents"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    key: Mapped[str] = mapped_column(String(64), unique=True)
    label: Mapped[str] = mapped_column(String(200))
    file_path: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(2))
    focus_tags: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list)
