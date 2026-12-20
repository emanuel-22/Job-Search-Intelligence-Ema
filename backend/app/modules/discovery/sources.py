"""Source (watchlist) management: list, add, enable/disable, edit queries and delete.

Sources are configuration, not personal data: a board token, search terms and an attribution.
The `manual` import source is part of the schema (seeded by a migration) and cannot be edited
or deleted here.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, DomainValidationError, NotFoundError
from app.modules.discovery.adapters.registry import ADAPTERS
from app.modules.discovery.models import JobPosting, JobSighting, Source, SourceSyncState
from app.modules.discovery.schemas import SourceCreateIn, SourceOut, SourceUpdateIn
from app.modules.discovery.watchlist import (
    SourceSpec,
    ats_board,
    example_specs,
    spec_from_careers_url,
)

# Adapters whose search terms live in `config["queries"]`.
QUERY_ADAPTERS = frozenset({"getonbrd", "himalayas"})


@dataclass(frozen=True)
class AddSpecsResult:
    created: list[str]
    existing: list[str]


class SourceService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def list(self) -> list[SourceOut]:
        rows = self.session.execute(
            select(Source, SourceSyncState)
            .outerjoin(SourceSyncState, SourceSyncState.source_id == Source.id)
            .order_by(Source.kind.desc(), Source.label)
        )
        return [_out(source, state) for source, state in rows]

    def get(self, key: str) -> SourceOut:
        source = self._require(key)
        return _out(source, self.session.get(SourceSyncState, source.id))

    def add(self, data: SourceCreateIn) -> SourceOut:
        if data.careers_url:
            spec = spec_from_careers_url(str(data.careers_url), data.label)
            if spec is None:
                raise DomainValidationError(
                    "unsupported careers URL: only Greenhouse, Lever and Ashby boards "
                    "(boards.greenhouse.io/<empresa>, jobs.lever.co/<empresa>, "
                    "jobs.ashbyhq.com/<empresa>)"
                )
        else:
            spec = ats_board(data.adapter, data.board, data.label)  # type: ignore[arg-type]
        if self.session.scalar(select(Source).where(Source.key == spec.key)):
            raise ConflictError(f"source '{spec.key}' already exists", key=spec.key)
        self.session.add(_from_spec(spec))
        self.session.commit()
        return self.get(spec.key)

    def add_specs(self, specs: Iterable[SourceSpec]) -> AddSpecsResult:
        """Idempotent bulk add (examples, registry import): existing keys are left untouched."""
        created: list[str] = []
        existing: list[str] = []
        known = set(self.session.scalars(select(Source.key)))
        for spec in specs:
            if spec.key in known:
                existing.append(spec.key)
                continue
            self.session.add(_from_spec(spec))
            known.add(spec.key)
            created.append(spec.key)
        self.session.commit()
        return AddSpecsResult(created=created, existing=existing)

    def seed_examples(self) -> AddSpecsResult:
        return self.add_specs(example_specs())

    def update(self, key: str, data: SourceUpdateIn) -> SourceOut:
        source = self._require_editable(key)
        if data.enabled is not None:
            source.enabled = data.enabled
        if data.label is not None:
            source.label = data.label.strip()
        if data.queries is not None:
            if source.adapter not in QUERY_ADAPTERS:
                raise DomainValidationError(f"source '{key}' does not use search terms")
            queries = list(dict.fromkeys(q.strip() for q in data.queries if q.strip()))
            if not queries:
                raise DomainValidationError("at least one search term is required")
            # Reassign (not mutate) so SQLAlchemy detects the JSONB change.
            source.config = {**(source.config or {}), "queries": queries}
        self.session.commit()
        return self.get(key)

    def delete(self, key: str) -> None:
        source = self._require_editable(key)
        referenced = self.session.scalar(
            select(
                exists().where(JobSighting.source_id == source.id)
                | exists().where(JobPosting.source_id == source.id)
            )
        )
        if referenced:
            raise ConflictError(
                f"source '{key}' already found postings; disable it instead of deleting it",
                key=key,
            )
        self.session.delete(source)
        self.session.commit()

    def _require(self, key: str) -> Source:
        source = self.session.scalar(select(Source).where(Source.key == key))
        if source is None:
            raise NotFoundError(f"source '{key}' not found")
        return source

    def _require_editable(self, key: str) -> Source:
        source = self._require(key)
        if source.kind == "import":
            raise DomainValidationError(f"source '{key}' is built in and cannot be changed")
        return source


def _from_spec(spec: SourceSpec) -> Source:
    if spec.adapter not in ADAPTERS:
        raise DomainValidationError(f"unknown adapter '{spec.adapter}'")
    return Source(
        key=spec.key,
        kind=spec.kind,
        adapter=spec.adapter,
        label=spec.label,
        config=dict(spec.config),
        enabled=True,
        attribution=spec.attribution,
    )


def _out(source: Source, state: SourceSyncState | None) -> SourceOut:
    return SourceOut(
        key=source.key,
        label=source.label,
        kind=source.kind,  # type: ignore[arg-type]
        adapter=source.adapter,
        enabled=source.enabled,
        config=source.config or {},
        attribution=source.attribution,
        last_success_window_end=state.last_success_window_end if state else None,
        last_success_at=state.last_success_at if state else None,
        last_attempt_at=state.last_attempt_at if state else None,
        consecutive_failures=state.consecutive_failures if state else 0,
        last_error=state.last_error if state else None,
    )
