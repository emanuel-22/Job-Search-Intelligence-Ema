"""On-demand incremental search: create runs and compute each source's window (ADR-0011).

Window per source (half-open, UTC):
- incremental, first time:  [start - FIRST_SEARCH_DAYS - extra_lookback, start)
- incremental, afterwards:  [cursor - overlap - extra_lookback, start)
- custom period:            [date_from 00:00, date_to + 1 day 00:00) in the app timezone,
                            clipped to `start`. Custom runs never move cursors.

The overlap re-reads a little of the previous window so a posting indexed late by its source
is not lost; deduplication makes the re-read harmless. `extra_lookback_hours` covers sources
that publish with a delay (Remotive: 24 h).

Only one search can be active at a time: a partial unique index on `search_runs` enforces it
in the database, and `start()` turns a collision into a 409 carrying the active run id.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.clock import Clock, SystemClock
from app.core.errors import ConflictError, DomainValidationError, NotFoundError
from app.modules.discovery.dates import at_local_midnight
from app.modules.discovery.models import (
    ACTIVE_RUN_STATUSES,
    SearchRun,
    SearchRunSource,
    Source,
    SourceSyncState,
)
from app.modules.discovery.ports import FetchWindow
from app.modules.discovery.schemas import RunSourceOut, SearchRunIn, SearchRunOut

# A run whose heartbeat is older than this is considered dead (process killed, restart...).
STALE_AFTER = timedelta(seconds=90)
MAX_CUSTOM_DAYS = 90


@dataclass(frozen=True)
class WindowSettings:
    first_search_days: int
    overlap: timedelta

    @classmethod
    def from_settings(cls) -> "WindowSettings":
        s = get_settings()
        return cls(s.first_search_days, timedelta(minutes=s.search_overlap_minutes))


def incremental_window(
    cursor: datetime | None, start: datetime, ws: WindowSettings, extra_lookback: timedelta
) -> FetchWindow:
    if cursor is None:
        begin = start - timedelta(days=ws.first_search_days)
    else:
        begin = min(cursor - ws.overlap, start)
    return FetchWindow(start=begin - extra_lookback, end=start)


def custom_window(
    date_from: date, date_to: date, start: datetime, tz: ZoneInfo, extra_lookback: timedelta
) -> FetchWindow:
    begin = at_local_midnight(date_from, tz) - extra_lookback
    end = min(at_local_midnight(date_to + timedelta(days=1), tz), start)
    return FetchWindow(start=begin, end=end)


def extra_lookback_of(source: Source) -> timedelta:
    hours = (source.config or {}).get("extra_lookback_hours", 0)
    return timedelta(hours=float(hours)) if isinstance(hours, int | float) else timedelta()


class SearchService:
    def __init__(
        self,
        session: Session,
        clock: Clock | None = None,
        timezone: str | None = None,
        window_settings: WindowSettings | None = None,
    ) -> None:
        self.session = session
        self.clock = clock or SystemClock()
        self.timezone = ZoneInfo(timezone or get_settings().app_timezone)
        self.ws = window_settings or WindowSettings.from_settings()

    def start(self, data: SearchRunIn, trigger: str = "manual") -> SearchRunOut:
        """Create a queued run with one pending entry per source. Execution is separate."""
        now = self.clock.now()
        self.recover_interrupted()
        if active := self._active_run():
            raise ConflictError("a search is already running", active_run_id=str(active.id))

        if data.mode == "custom":
            assert data.date_from and data.date_to  # guaranteed by SearchRunIn
            today = now.astimezone(self.timezone).date()
            if data.date_from > today:
                raise DomainValidationError("the custom period cannot start in the future")
            if (data.date_to - data.date_from).days > MAX_CUSTOM_DAYS:
                raise DomainValidationError(
                    f"the custom period cannot exceed {MAX_CUSTOM_DAYS} days"
                )

        sources = self._sources(data.sources)
        run = SearchRun(
            trigger=trigger,
            mode=data.mode,
            status="queued",
            custom_from=at_local_midnight(data.date_from, self.timezone)
            if data.date_from and data.mode == "custom"
            else None,
            custom_to=at_local_midnight(data.date_to + timedelta(days=1), self.timezone)
            if data.date_to and data.mode == "custom"
            else None,
            heartbeat_at=now,
            totals={},
        )
        self.session.add(run)
        try:
            self.session.flush()
        except IntegrityError as exc:  # another request created a run at the same moment
            self.session.rollback()
            active = self._active_run()
            raise ConflictError(
                "a search is already running", active_run_id=str(active.id) if active else None
            ) from exc

        for position, source in enumerate(sources):
            window = self._window(source, data, now)
            self.session.add(
                SearchRunSource(
                    search_run_id=run.id,
                    source_id=source.id,
                    position=position,
                    status="pending",
                    window_start=window.start,
                    window_end=window.end,
                )
            )
        self.session.commit()
        return self.get(run.id)

    def get(self, run_id: uuid.UUID) -> SearchRunOut:
        # populate_existing: re-read progress written by the runner (another session/thread).
        run = self.session.get(SearchRun, run_id, populate_existing=True)
        if run is None:
            raise NotFoundError("search run not found")
        return run_out(run)

    def list_runs(self, limit: int = 20) -> list[SearchRunOut]:
        runs = self.session.scalars(
            select(SearchRun).order_by(SearchRun.created_at.desc()).limit(limit)
        )
        return [run_out(run) for run in runs]

    def recover_interrupted(self) -> int:
        """Mark active runs whose heartbeat stopped as `interrupted` (crash or restart)."""
        now = self.clock.now()
        stale = list(
            self.session.scalars(
                select(SearchRun).where(
                    SearchRun.status.in_(ACTIVE_RUN_STATUSES),
                    SearchRun.heartbeat_at < now - STALE_AFTER,
                )
            )
        )
        for run in stale:
            run.status = "interrupted"
            run.finished_at = now
            run.error_summary = "the search stopped unexpectedly (no heartbeat)"
            for entry in run.sources:
                if entry.status in ("pending", "running"):
                    entry.status = "failed" if entry.status == "running" else "skipped"
                    entry.error = "interrupted"
        if stale:
            self.session.commit()
        return len(stale)

    # --- helpers ---
    def _active_run(self) -> SearchRun | None:
        return self.session.scalar(
            select(SearchRun).where(SearchRun.status.in_(ACTIVE_RUN_STATUSES)).limit(1)
        )

    def _sources(self, keys: list[str] | None) -> list[Source]:
        stmt = select(Source).where(Source.kind != "import").order_by(Source.kind, Source.label)
        if keys:
            stmt = stmt.where(Source.key.in_(keys))
            sources = list(self.session.scalars(stmt))
            missing = sorted(set(keys) - {s.key for s in sources})
            if missing:
                raise NotFoundError(f"unknown sources: {', '.join(missing)}")
            disabled = [s.key for s in sources if not s.enabled]
            if disabled:
                raise DomainValidationError(f"disabled sources: {', '.join(disabled)}")
            return sources
        sources = list(self.session.scalars(stmt.where(Source.enabled.is_(True))))
        if not sources:
            raise DomainValidationError(
                "there are no enabled sources: add one in /fuentes or load the examples"
            )
        return sources

    def _window(self, source: Source, data: SearchRunIn, now: datetime) -> FetchWindow:
        extra = extra_lookback_of(source)
        if data.mode == "custom":
            assert data.date_from and data.date_to
            return custom_window(data.date_from, data.date_to, now, self.timezone, extra)
        state = self.session.get(SourceSyncState, source.id)
        cursor = state.last_success_window_end if state else None
        return incremental_window(cursor, now, self.ws, extra)


def run_out(run: SearchRun) -> SearchRunOut:
    return SearchRunOut(
        id=run.id,
        trigger=run.trigger,
        mode=run.mode,  # type: ignore[arg-type]
        status=run.status,  # type: ignore[arg-type]
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        heartbeat_at=run.heartbeat_at,
        custom_from=run.custom_from,
        custom_to=run.custom_to,
        totals=run.totals or {},
        error_summary=run.error_summary,
        sources=[
            RunSourceOut(
                source_key=e.source.key,
                label=e.source.label,
                adapter=e.source.adapter,
                attribution=e.source.attribution,
                status=e.status,  # type: ignore[arg-type]
                window_start=e.window_start,
                window_end=e.window_end,
                started_at=e.started_at,
                finished_at=e.finished_at,
                fetched=e.fetched,
                out_of_window=e.out_of_window,
                new_postings=e.new_postings,
                updated=e.updated,
                reposted=e.reposted,
                duplicates=e.duplicates,
                discarded=e.discarded,
                unconfirmed_date=e.unconfirmed_date,
                closed=e.closed,
                errors=e.errors,
                api_calls=e.api_calls,
                duration_ms=e.duration_ms,
                error=e.error,
            )
            for e in run.sources
        ],
    )
