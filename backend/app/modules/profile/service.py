"""Profile use cases: save with versioning, import/export, manage sources and base CVs.

Versioning rule: a new immutable version is created only when the document content actually
changes (compared by a SHA-256 of its canonical JSON). Re-importing the same file is a no-op.
"""

import hashlib
import json
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.clock import Clock, SystemClock
from app.core.errors import ConflictError, DomainValidationError, NotFoundError
from app.modules.profile.models import CVDocument, Profile, ProfileSource, ProfileVersion
from app.modules.profile.repository import ProfileRepository
from app.modules.profile.schemas import (
    CVDocumentIn,
    CVDocumentOut,
    ProfileDocument,
    ProfileImportFile,
    ProfileOut,
    ProfileVersionOut,
    SourceIn,
    SourceOut,
)


def document_hash(document: ProfileDocument) -> str:
    canonical = json.dumps(document.model_dump(mode="json"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class SaveResult:
    version: int
    created_new_version: bool


class ProfileService:
    def __init__(self, session: Session, clock: Clock | None = None) -> None:
        self.session = session
        self.repo = ProfileRepository(session)
        self.clock = clock or SystemClock()

    # --- queries ---
    def get(self) -> ProfileOut:
        profile = self._require_profile()
        return ProfileOut(
            version=profile.current_version,
            updated_at=profile.updated_at,
            document=ProfileDocument.model_validate(profile.document),
            sources=[SourceOut.model_validate(s) for s in self.repo.list_sources()],
            cv_documents=[CVDocumentOut.model_validate(c) for c in self.repo.list_cv_documents()],
        )

    def list_versions(self) -> list[ProfileVersionOut]:
        profile = self._require_profile()
        return [ProfileVersionOut.model_validate(v) for v in self.repo.list_versions(profile)]

    # --- commands ---
    def save_document(
        self, document: ProfileDocument, change_note: str | None = None
    ) -> SaveResult:
        missing = document.referenced_source_keys() - {s.key for s in self.repo.list_sources()}
        if missing:
            raise DomainValidationError(f"profile references unknown sources: {sorted(missing)}")
        result = self._save(document, change_note)
        self.session.commit()
        return result

    def import_file(self, data: ProfileImportFile, change_note: str | None = None) -> SaveResult:
        """Upsert sources and base CVs, then save the document — all in one transaction."""
        for source in data.sources:
            self._upsert_source(source)
        for cv in data.cv_documents:
            self._upsert_cv_document(cv)
        self.session.flush()
        result = self._save(data.profile, change_note or "import")
        now = self.clock.now()
        for key in data.profile.referenced_source_keys():
            source = self.repo.get_source(key)
            if source is not None:
                source.last_imported_at = now
        self.session.commit()
        return result

    def export_file(self) -> ProfileImportFile:
        current = self.get()
        return ProfileImportFile(
            profile=current.document,
            sources=[
                SourceIn.model_validate(s.model_dump(exclude={"last_imported_at"}))
                for s in current.sources
            ],
            cv_documents=[
                CVDocumentIn.model_validate(c.model_dump()) for c in current.cv_documents
            ],
        )

    def add_source(self, data: SourceIn) -> SourceOut:
        if self.repo.get_source(data.key) is not None:
            raise ConflictError(f"source '{data.key}' already exists")
        source = self._upsert_source(data)
        self.session.commit()
        return SourceOut.model_validate(source)

    def delete_source(self, key: str) -> None:
        source = self.repo.get_source(key)
        if source is None:
            raise NotFoundError(f"source '{key}' not found")
        profile = self.repo.get_profile()
        if profile is not None:
            used = ProfileDocument.model_validate(profile.document).referenced_source_keys()
            if key in used:
                raise ConflictError(f"source '{key}' is referenced by the profile")
        self.repo.delete(source)
        self.session.commit()

    # --- internals ---
    def _require_profile(self) -> Profile:
        profile = self.repo.get_profile()
        if profile is None:
            raise NotFoundError("no profile yet: import one with `jsi profile import <file>`")
        return profile

    def _save(self, document: ProfileDocument, change_note: str | None) -> SaveResult:
        digest = document_hash(document)
        payload = document.model_dump(mode="json")
        profile = self.repo.get_profile()
        if profile is None:
            profile = Profile(document=payload, document_hash=digest, current_version=1)
            self.repo.add(profile)
            self.session.flush()
        elif profile.document_hash == digest:
            return SaveResult(version=profile.current_version, created_new_version=False)
        else:
            profile.document = payload
            profile.document_hash = digest
            profile.current_version += 1
        self.repo.add(
            ProfileVersion(
                profile_id=profile.id,
                version=profile.current_version,
                document=payload,
                document_hash=digest,
                change_note=change_note,
            )
        )
        self.session.flush()
        return SaveResult(version=profile.current_version, created_new_version=True)

    def _upsert_source(self, data: SourceIn) -> ProfileSource:
        source = self.repo.get_source(data.key) or ProfileSource(key=data.key)
        source.kind = data.kind
        source.label = data.label
        source.url = str(data.url) if data.url else None
        source.file_path = data.file_path
        source.notes = data.notes
        self.repo.add(source)
        return source

    def _upsert_cv_document(self, data: CVDocumentIn) -> CVDocument:
        cv = self.repo.get_cv_document(data.key) or CVDocument(key=data.key)
        cv.label = data.label
        cv.file_path = data.file_path
        cv.language = data.language
        cv.focus_tags = data.focus_tags
        self.repo.add(cv)
        return cv
