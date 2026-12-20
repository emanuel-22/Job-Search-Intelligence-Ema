"""Application Tracker use cases: read a candidacy, record an event, list candidacies.

Only records what the owner did elsewhere; it never applies, sends CVs or writes to anyone.
"""

import uuid

from sqlalchemy.orm import Session

from app.core.clock import Clock, SystemClock
from app.core.errors import DomainValidationError, NotFoundError
from app.modules.discovery.repository import DiscoveryRepository
from app.modules.discovery.service import posting_summary
from app.modules.profile.repository import ProfileRepository
from app.modules.tracker.models import Application, ApplicationEvent
from app.modules.tracker.repository import TrackerRepository
from app.modules.tracker.schemas import (
    ApplicationEventIn,
    ApplicationEventOut,
    ApplicationListItemOut,
    ApplicationListOut,
    ApplicationOut,
)
from app.modules.tracker.states import (
    APPLICATION_STATUSES,
    BEFORE_APPLYING,
    ApplicationStatus,
    allowed_next,
    classify,
)

STATUS_LABELS = {
    "new": "Nueva",
    "no_application": "Sin postulación registrada",
    "availability_pending": "Falta confirmar disponibilidad",
    "applied_pending": "Postulada/Pendiente",
    "interviewing": "En entrevista",
    "offer_received": "Oferta recibida",
    "rejected": "Rechazada",
    "discarded": "Descartada por mí",
    "closed": "Vacante cerrada",
}


class TrackerService:
    def __init__(self, session: Session, clock: Clock | None = None) -> None:
        self.session = session
        self.clock = clock or SystemClock()
        self.repo = TrackerRepository(session)

    def get(self, posting_id: uuid.UUID) -> ApplicationOut:
        self._require_posting(posting_id)
        return application_out(posting_id, self.repo.get(posting_id))

    def record(self, posting_id: uuid.UUID, data: ApplicationEventIn) -> ApplicationOut:
        self._require_posting(posting_id)
        now = self.clock.now()
        application = self.repo.get(posting_id)
        current: ApplicationStatus = application.status if application else "new"  # type: ignore[assignment]

        kind = classify(current, data.status, data.correction)
        if kind is None:
            raise DomainValidationError(
                f"No se puede pasar de «{STATUS_LABELS[current]}» a "
                f"«{STATUS_LABELS[data.status]}». Si fue un error, registralo como corrección.",
                allowed=allowed_next(current),
            )
        if kind == "note" and not data.note:
            raise DomainValidationError("Para dejar el mismo estado, escribí una nota.")
        occurred_at = data.occurred_at or now
        if occurred_at > now:
            raise DomainValidationError("La fecha no puede ser futura.")
        if data.cv_key and ProfileRepository(self.session).get_cv_document(data.cv_key) is None:
            raise DomainValidationError(f"No hay un CV base con la clave «{data.cv_key}».")

        if application is None:
            application = Application(
                job_posting_id=posting_id, status=data.status, created_at=now, updated_at=now
            )
            self.repo.add(application)

        application.events.append(
            ApplicationEvent(
                position=len(application.events) + 1,
                kind=kind,
                from_status=current,
                to_status=data.status,
                note=data.note or None,
                occurred_at=occurred_at,
                recorded_at=now,
            )
        )
        application.status = data.status
        application.updated_at = now
        if data.status == "applied_pending" and application.applied_at is None:
            application.applied_at = occurred_at
        elif kind == "correction" and data.status in BEFORE_APPLYING:
            # Corrected back to before applying: it was not an application after all.
            application.applied_at = None
            application.cv_used_key = None
        if data.cv_key:
            application.cv_used_key = data.cv_key

        self.session.commit()
        return application_out(posting_id, application)

    def list_applications(
        self, statuses: list[ApplicationStatus] | None = None
    ) -> ApplicationListOut:
        rows = self.repo.list_with_postings(list(statuses) if statuses else None)
        reasons = DiscoveryRepository(self.session).active_discard_reasons([p.id for _, p in rows])
        counts = self.repo.count_by_status()
        return ApplicationListOut(
            items=[
                ApplicationListItemOut(
                    posting=posting_summary(p, reasons.get(p.id)),
                    application=application_out(p.id, a),
                )
                for a, p in rows
            ],
            counts={s: counts.get(s, 0) for s in APPLICATION_STATUSES if s != "new"},
        )

    def statuses_for(self, posting_ids: list[uuid.UUID]) -> dict[uuid.UUID, ApplicationStatus]:
        """Current status of each posting (missing ones are "new"); for list views."""
        found = self.repo.by_postings(posting_ids)
        return {pid: (found[pid].status if pid in found else "new") for pid in posting_ids}  # type: ignore[misc]

    def _require_posting(self, posting_id: uuid.UUID) -> None:
        if DiscoveryRepository(self.session).get_posting(posting_id) is None:
            raise NotFoundError("Vacante no encontrada.")


def application_out(posting_id: uuid.UUID, application: Application | None) -> ApplicationOut:
    if application is None:
        return ApplicationOut(
            posting_id=posting_id,
            status="new",
            applied_at=None,
            cv_used_key=None,
            updated_at=None,
            allowed_next=allowed_next("new"),
            events=[],
        )
    status: ApplicationStatus = application.status  # type: ignore[assignment]
    return ApplicationOut(
        posting_id=posting_id,
        status=status,
        applied_at=application.applied_at,
        cv_used_key=application.cv_used_key,
        updated_at=application.updated_at,
        allowed_next=allowed_next(status),
        events=[ApplicationEventOut.model_validate(e) for e in application.events],
    )
