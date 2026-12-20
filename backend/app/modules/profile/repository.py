"""Data access for the profile module. Only this file builds queries."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.profile.models import CVDocument, Profile, ProfileSource, ProfileVersion


class ProfileRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    # --- profile (single-user: at most one row, ADR-0007) ---
    def get_profile(self) -> Profile | None:
        return self.session.scalars(select(Profile).limit(1)).first()

    def add(self, entity: object) -> None:
        self.session.add(entity)

    def list_versions(self, profile: Profile) -> list[ProfileVersion]:
        stmt = (
            select(ProfileVersion)
            .where(ProfileVersion.profile_id == profile.id)
            .order_by(ProfileVersion.version.desc())
        )
        return list(self.session.scalars(stmt))

    # --- sources ---
    def list_sources(self) -> list[ProfileSource]:
        return list(self.session.scalars(select(ProfileSource).order_by(ProfileSource.key)))

    def get_source(self, key: str) -> ProfileSource | None:
        return self.session.scalars(select(ProfileSource).where(ProfileSource.key == key)).first()

    def delete(self, entity: object) -> None:
        self.session.delete(entity)

    # --- base CVs ---
    def list_cv_documents(self) -> list[CVDocument]:
        return list(self.session.scalars(select(CVDocument).order_by(CVDocument.key)))

    def get_cv_document(self, key: str) -> CVDocument | None:
        return self.session.scalars(select(CVDocument).where(CVDocument.key == key)).first()
