"""Executes a search run, source by source (ADR-0011, docs/BACKLOG.md E3).

For each source of the run:
1. Skip it if it was disabled meanwhile, or if it was consulted more recently than its own
   `min_interval_hours` (Remotive asks for at most ~4 calls a day).
2. Fetch everything first. A network/API failure marks the source `failed`, rolls back its
   partial work and leaves its cursor where it was, so the next search retries that window.
3. For every item:
   - already known (same source + external id) and unchanged: only touch it (`last_seen_at`);
   - known but changed, or new and published inside the window: run the shared pipeline;
   - new but published before the window: skip it (`out_of_window`).
4. Snapshot sources (ATS boards list every open posting): a posting missing from two
   consecutive successful snapshots is closed (`missing-2-snapshots`), reversibly.
5. On success, the cursor moves to the window end (incremental mode only), or to the
   publication date of the earliest item that could not be stored, so it is read again.

Each source commits on its own, so one failing source never blocks the others (CA-SEARCH-2).
After the sources, a few links of postings from non-ATS sources are verified through the
official ATS APIs (US-3.5).
"""

import re
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from pydantic import ValidationError
from sqlalchemy import exists, or_, select, text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.clock import Clock, SystemClock
from app.core.errors import ConflictError, NotFoundError
from app.db import get_engine, get_sessionmaker
from app.logging_config import get_logger
from app.modules.discovery.adapters.base import ApiAdapter
from app.modules.discovery.adapters.registry import build_adapter
from app.modules.discovery.http import HttpFetcher, SourceError
from app.modules.discovery.models import (
    ACTIVE_RUN_STATUSES,
    JobPosting,
    JobSighting,
    PostingDiscard,
    SearchRun,
    SearchRunSource,
    Source,
    SourceSyncState,
)
from app.modules.discovery.pipeline import bounded_id, prepare
from app.modules.discovery.ports import FetchWindow, RawItem
from app.modules.discovery.schemas import PostingCandidate, SearchRunOut
from app.modules.discovery.search import run_out
from app.modules.discovery.service import DiscoveryService

log = get_logger(__name__)

FetcherFactory = Callable[[], HttpFetcher]
AdapterFactory = Callable[[Source, HttpFetcher], ApiAdapter]

LOCK_KEY = 0x4A534953  # "JSIS": PostgreSQL advisory lock for search execution
HEARTBEAT_SECONDS = 15
MISSING_SNAPSHOTS_TO_CLOSE = 2
LINK_CHECK_LIMIT = 30
LINK_RECHECK_AFTER = timedelta(hours=24)
COUNTERS = (
    "fetched",
    "out_of_window",
    "new_postings",
    "updated",
    "reposted",
    "duplicates",
    "discarded",
    "unconfirmed_date",
    "closed",
    "errors",
    "api_calls",
)
_OUTCOME_COUNTER = {
    "new": "new_postings",
    "updated": "updated",
    "reposted": "reposted",
    "unchanged": "duplicates",
    "discarded": "discarded",
}


class SearchRunner:
    def __init__(
        self,
        session: Session,
        clock: Clock | None = None,
        fetcher_factory: FetcherFactory = HttpFetcher,
        adapter_factory: AdapterFactory = build_adapter,
        timezone: str | None = None,
        check_links: bool = True,
    ) -> None:
        self.session = session
        self.clock = clock or SystemClock()
        self.fetcher_factory = fetcher_factory
        self.adapter_factory = adapter_factory
        self.discovery = DiscoveryService(session, clock=self.clock, timezone=timezone)
        self.check_links = check_links

    def run(self, run_id: uuid.UUID) -> SearchRunOut:
        run = self.session.get(SearchRun, run_id)
        if run is None:
            raise NotFoundError("search run not found")
        if run.status != "queued":
            raise ConflictError(f"search run is {run.status}, not queued")
        run.status = "running"
        run.started_at = run.heartbeat_at = self.clock.now()
        self.session.commit()
        try:
            for entry in run.sources:
                self._run_source(run, entry)
            links = self._check_links() if self.check_links else {}
            self._finish(run, links)
        except Exception as exc:  # noqa: BLE001 - a run must always end in a final state
            self.session.rollback()
            log.exception("search_run_crashed", run_id=str(run_id))
            run.status = "failed"
            run.finished_at = self.clock.now()
            run.error_summary = f"unexpected error: {type(exc).__name__}"
            for entry in run.sources:
                if entry.status in ("pending", "running"):
                    entry.status = "skipped" if entry.status == "pending" else "failed"
            self.session.commit()
        return run_out(run)

    # --- one source ---
    def _run_source(self, run: SearchRun, entry: SearchRunSource) -> None:
        source = entry.source
        now = self.clock.now()
        state = self._state(source)
        if not source.enabled:
            return self._skip(entry, "source disabled")
        interval = (source.config or {}).get("min_interval_hours")
        if (
            isinstance(interval, int | float)
            and state.last_attempt_at
            and now - state.last_attempt_at < timedelta(hours=interval)
        ):
            return self._skip(entry, f"consulted less than {interval} h ago (source limit)")

        entry.status = "running"
        entry.started_at = now
        entry.attempts += 1
        state.last_attempt_at = now
        self.session.commit()

        started = time.monotonic()
        fetcher = self.fetcher_factory()
        window = FetchWindow(start=entry.window_start, end=entry.window_end)
        try:
            adapter = self.adapter_factory(source, fetcher)
            items = list(adapter.fetch(window))
            entry.fetched = len(items)
            seen, failed_at = self._process(run, entry, source, adapter, items, window)
            if adapter.snapshot:
                entry.closed = self._close_missing(source, seen)
        except Exception as exc:  # noqa: BLE001 - isolate the source; others keep running
            self.session.rollback()
            log.warning("search_source_failed", source=source.key, error=_error_text(exc))
            entry.status = "failed"
            entry.error = _error_text(exc)
            entry.finished_at = self.clock.now()
            entry.api_calls = fetcher.calls
            entry.duration_ms = int((time.monotonic() - started) * 1000)
            state.consecutive_failures += 1
            state.last_error = entry.error
            self.session.commit()
            return

        finished = self.clock.now()
        entry.status = "succeeded"
        entry.finished_at = finished
        entry.api_calls = fetcher.calls
        entry.duration_ms = int((time.monotonic() - started) * 1000)
        state.last_success_at = finished
        state.consecutive_failures = 0
        state.last_error = None
        if run.mode == "incremental":  # custom periods never move the cursor
            # Items that could not be stored hold the cursor back, so the next search reads
            # them again instead of leaving them behind, outside every future window.
            state.last_success_window_end = min([window.end, *failed_at])
        self.session.commit()

    def _process(
        self,
        run: SearchRun,
        entry: SearchRunSource,
        source: Source,
        adapter: ApiAdapter,
        items: list[RawItem],
        window: FetchWindow,
    ) -> tuple[set[uuid.UUID], list[datetime]]:
        """Ingest the fetched items.

        Returns the ids of the postings seen in this fetch and the publication dates of the
        items that could not be stored.
        """
        ctx = self.discovery.parse_context()
        seen: set[uuid.UUID] = set()
        failed_at: list[datetime] = []
        for item in items:
            try:
                candidate = adapter.parse(item, ctx)
            except (ValidationError, KeyError, TypeError, ValueError) as exc:
                log.warning(
                    "search_item_unparseable",
                    source=source.key,
                    external_id=item.external_id,
                    error=_error_text(exc),
                )
                entry.errors += 1
                continue
            external_id = bounded_id(candidate.external_id)
            known = (
                self.discovery.repo.find_by_external_id(source.id, external_id)
                if external_id
                else None
            )
            if known is not None and _unchanged(known, candidate):
                known.last_seen_at = self.clock.now()
                known.missing_snapshot_count = 0
                entry.duplicates += 1
                seen.add(known.id)
                continue
            if known is None and not _in_window(candidate, window):
                entry.out_of_window += 1
                continue
            try:
                with self.session.begin_nested():  # one bad item never spoils the source
                    result = self.discovery.ingest(source, adapter, item, run.id, candidate)
                    posting = self.session.get(JobPosting, result.posting_id)
                    if posting is not None:
                        posting.missing_snapshot_count = 0
            except SQLAlchemyError as exc:
                log.warning(
                    "search_item_failed",
                    source=source.key,
                    external_id=item.external_id,
                    error=_error_text(exc),
                )
                entry.errors += 1
                if candidate.posted_at:
                    failed_at.append(candidate.posted_at)
                continue
            seen.add(result.posting_id)
            counter = _OUTCOME_COUNTER[result.outcome]
            setattr(entry, counter, getattr(entry, counter) + 1)
            if result.outcome == "new" and candidate.date_confidence != "confirmed":
                entry.unconfirmed_date += 1
        return seen, failed_at

    def _close_missing(self, source: Source, seen: set[uuid.UUID]) -> int:
        """Snapshot sources: count absences; close after two consecutive successful snapshots."""
        now = self.clock.now()
        from_this_source = exists().where(
            JobSighting.job_posting_id == JobPosting.id,
            JobSighting.source_id == source.id,
            JobSighting.external_id.is_not(None),
        )
        closed = 0
        for posting in self.session.scalars(
            select(JobPosting).where(JobPosting.status == "open", from_this_source)
        ):
            if posting.id in seen:
                continue
            posting.missing_snapshot_count += 1
            if posting.missing_snapshot_count >= MISSING_SNAPSHOTS_TO_CLOSE:
                posting.status = "closed"
                posting.closed_at = now
                self.session.add(
                    PostingDiscard(
                        job_posting_id=posting.id,
                        reason="closed",
                        detail=f"ya no aparece en el tablero de {source.label}",
                        rule_ref="missing-2-snapshots",
                        discarded_at=now,
                    )
                )
                closed += 1
        return closed

    # --- link verification (US-3.5) ---
    def _check_links(self) -> dict[str, int]:
        now = self.clock.now()
        postings = list(
            self.session.scalars(
                select(JobPosting)
                .join(Source, Source.id == JobPosting.source_id)
                .where(
                    JobPosting.status == "open",
                    Source.kind != "snapshot",
                    or_(
                        JobPosting.link_key.like("greenhouse:%"),
                        JobPosting.link_key.like("lever:%"),
                    ),
                    or_(
                        JobPosting.link_checked_at.is_(None),
                        JobPosting.link_checked_at < now - LINK_RECHECK_AFTER,
                    ),
                )
                .order_by(JobPosting.first_discovered_at.desc())
                .limit(LINK_CHECK_LIMIT)
            )
        )
        fetcher = self.fetcher_factory()
        checked = invalid = 0
        for posting in postings:
            api_url = link_api_url(posting.canonical_url)
            if api_url is None:
                continue
            try:
                status = fetcher.status(api_url)
            except SourceError:
                continue  # unknown: try again in a later search
            if status in (404, 410):
                posting.link_status = "invalid"
                posting.status = "closed"
                posting.closed_at = now
                self.session.add(
                    PostingDiscard(
                        job_posting_id=posting.id,
                        reason="invalid_link",
                        detail=f"la API oficial del ATS respondió {status}",
                        rule_ref="link-check",
                        discarded_at=now,
                    )
                )
                invalid += 1
            elif status < 400:
                posting.link_status = "ok"
            else:
                continue
            posting.link_checked_at = now
            checked += 1
        self.session.commit()
        return {"links_checked": checked, "links_invalid": invalid, "link_api_calls": fetcher.calls}

    # --- helpers ---
    def _state(self, source: Source) -> SourceSyncState:
        state = self.session.get(SourceSyncState, source.id)
        if state is None:
            state = SourceSyncState(source_id=source.id, consecutive_failures=0)
            self.session.add(state)
            self.session.flush()
        return state

    def _skip(self, entry: SearchRunSource, reason: str) -> None:
        entry.status = "skipped"
        entry.error = reason
        entry.finished_at = self.clock.now()
        self.session.commit()

    def _finish(self, run: SearchRun, links: dict[str, int]) -> None:
        failed = [e for e in run.sources if e.status == "failed"]
        succeeded = [e for e in run.sources if e.status == "succeeded"]
        run.status = "failed" if failed and not succeeded else "partial" if failed else "succeeded"
        run.totals = {name: sum(getattr(e, name) for e in run.sources) for name in COUNTERS} | {
            "sources_failed": len(failed),
            "sources_skipped": sum(e.status == "skipped" for e in run.sources),
            **links,
        }
        run.error_summary = "; ".join(f"{e.source.label}: {e.error}" for e in failed) or None
        run.finished_at = run.heartbeat_at = self.clock.now()
        self.session.commit()


def _in_window(candidate: PostingCandidate, window: FetchWindow) -> bool:
    """Unknown dates cannot be judged: they are ingested and land in "Fecha no verificada"."""
    return candidate.posted_at is None or candidate.posted_at >= window.start


def _unchanged(posting: JobPosting, candidate: PostingCandidate) -> bool:
    if posting.status == "closed":  # it reappeared: the pipeline reopens it as reposted
        return False
    return (
        prepare(candidate).content_hash == posting.content_hash
        and candidate.source_updated_at == posting.source_updated_at
        and (candidate.posted_at is None or candidate.posted_at == posting.posted_at)
    )


def _error_text(exc: Exception) -> str:
    if isinstance(exc, SourceError):
        return str(exc)
    return f"{type(exc).__name__}: {str(exc).splitlines()[0][:200] if str(exc) else ''}".rstrip(
        ": "
    )


_GREENHOUSE_HOST = re.compile(r"^(?:job-)?boards(\.eu)?\.greenhouse\.io$")
_GREENHOUSE_JOB = re.compile(r"^/([^/]+)/jobs/(\d+)")
_LEVER_HOST = re.compile(r"^jobs(\.eu)?\.lever\.co$")
_LEVER_JOB = re.compile(r"^/([^/]+)/([0-9a-fA-F-]{36})")


def link_api_url(url: str | None) -> str | None:
    """Official API URL that answers 404 when a Greenhouse/Lever posting no longer exists."""
    if not url:
        return None
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if (gh := _GREENHOUSE_HOST.match(host)) and (job := _GREENHOUSE_JOB.match(parts.path)):
        eu = ".eu" if gh.group(1) else ""
        return f"https://boards-api{eu}.greenhouse.io/v1/boards/{job.group(1)}/jobs/{job.group(2)}"
    if (lv := _LEVER_HOST.match(host)) and (job := _LEVER_JOB.match(parts.path)):
        eu = ".eu" if lv.group(1) else ""
        return f"https://api{eu}.lever.co/v0/postings/{job.group(1)}/{job.group(2)}"
    return None


# --- process-level execution (API background task and CLI) ----------------------------------


class _Heartbeat:
    """Refreshes `search_runs.heartbeat_at` from a side thread while a run executes, so a run
    killed with its process is detected as interrupted (SearchService.recover_interrupted)."""

    def __init__(self, run_id: uuid.UUID, clock: Clock) -> None:
        self.run_id = run_id
        self.clock = clock
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._beat, name="search-heartbeat", daemon=True)

    def __enter__(self) -> "_Heartbeat":
        self._thread.start()
        return self

    def __exit__(self, *_exc: object) -> None:
        self._stop.set()
        self._thread.join(timeout=5)

    def _beat(self) -> None:
        while not self._stop.wait(HEARTBEAT_SECONDS):
            try:
                with get_sessionmaker()() as session:
                    session.execute(
                        update(SearchRun)
                        .where(
                            SearchRun.id == self.run_id,
                            SearchRun.status.in_(ACTIVE_RUN_STATUSES),
                        )
                        .values(heartbeat_at=self.clock.now())
                    )
                    session.commit()
            except SQLAlchemyError:
                log.warning("search_heartbeat_failed", run_id=str(self.run_id))


# Callables run after every search with a fresh session (e.g. matching evaluates the new
# postings). Registered by the composition root (app.main / app.cli), so Discovery never
# imports the modules that depend on it (ADR-0013).
PostRunHook = Callable[[Session], object]
_post_run_hooks: list[PostRunHook] = []


def register_post_run_hook(hook: PostRunHook) -> None:
    if hook not in _post_run_hooks:
        _post_run_hooks.append(hook)


def _run_post_hooks() -> None:
    for hook in _post_run_hooks:
        try:
            with get_sessionmaker()() as session:
                hook(session)
        except Exception as exc:  # noqa: BLE001 - a failing hook must not fail the search
            log.warning(
                "post_run_hook_failed",
                hook=getattr(hook, "__name__", "hook"),
                error_type=type(exc).__name__,
            )


def execute_run(run_id: uuid.UUID) -> None:
    """Run a queued search in this process: own session, advisory lock and heartbeat.

    The advisory lock (held on a dedicated connection for the whole run) guarantees that the
    same database is never searched by two processes at once (e.g. the API and the CLI).
    """
    clock = SystemClock()
    with get_engine().connect() as lock_conn:
        if not lock_conn.scalar(text("SELECT pg_try_advisory_lock(:k)"), {"k": LOCK_KEY}):
            with get_sessionmaker()() as session:
                run = session.get(SearchRun, run_id)
                if run is not None and run.status == "queued":
                    run.status = "failed"
                    run.finished_at = clock.now()
                    run.error_summary = "another process is already executing a search"
                    session.commit()
            return
        try:
            with _Heartbeat(run_id, clock), get_sessionmaker()() as session:
                SearchRunner(session, clock=clock).run(run_id)
            _run_post_hooks()
        finally:
            lock_conn.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": LOCK_KEY})
            lock_conn.commit()
