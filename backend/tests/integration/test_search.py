"""On-demand incremental search against PostgreSQL (Iteration 3).

Covers CA-SEARCH-1..6, CA-QUAL-3 and the link check (US-3.5). Sources answer through
`httpx2.MockTransport` with fictitious payloads: no network.
"""

from datetime import UTC, date, datetime, timedelta

import httpx2
import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from app.core.errors import ConflictError
from app.db import get_session
from app.main import create_app
from app.modules.discovery.models import (
    JobPosting,
    PostingDiscard,
    SearchRun,
    Source,
    SourceSyncState,
)
from app.modules.discovery.router import get_launcher
from app.modules.discovery.runner import SearchRunner
from app.modules.discovery.schemas import ManualImportIn, SearchRunIn
from app.modules.discovery.search import SearchService, WindowSettings
from app.modules.discovery.service import DiscoveryService
from tests import api_payloads as p

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 19, 15, 0, tzinfo=UTC)
TZ = "America/Argentina/Buenos_Aires"
WS = WindowSettings(first_search_days=7, overlap=timedelta(minutes=60))
GH = "boards-api.greenhouse.io/v1/boards/ficticia/jobs"
LEVER = "api.lever.co/v0/postings/ficticia"
REMOTIVE = "remotive.com/api/remote-jobs"


def _source(session, key, adapter, kind="snapshot", **config) -> Source:
    source = Source(key=key, kind=kind, adapter=adapter, label=f"Ficticia {adapter}", config=config)
    session.add(source)
    session.flush()
    return source


@pytest.fixture
def greenhouse(session) -> Source:
    return _source(session, "greenhouse-ficticia", "greenhouse", board="ficticia")


@pytest.fixture
def lever(session) -> Source:
    return _source(session, "lever-ficticia", "lever", board="ficticia")


def searches(session, at=NOW) -> SearchService:
    return SearchService(session, clock=FixedClock(at), timezone=TZ, window_settings=WS)


def run_search(session, routes, at=NOW, check_links=False, **body):
    run = searches(session, at).start(SearchRunIn(**body))
    runner = SearchRunner(
        session,
        clock=FixedClock(at),
        fetcher_factory=lambda: p.fake_fetcher(p.route(routes)),
        timezone=TZ,
        check_links=check_links,
    )
    return runner.run(run.id)


def _entry(run, key):
    return next(s for s in run.sources if s.source_key == key)


def _state(session, source) -> SourceSyncState:
    session.expire_all()
    return session.get(SourceSyncState, source.id)


def _gh_jobs(*jobs):
    return {"jobs": list(jobs)}


IN_WINDOW = "2026-12-18T10:00:00-05:00"
OLD = "2026-11-01T10:00:00-05:00"


# --- CA-SEARCH-1: windows and cursor ---------------------------------------------------------


def test_first_search_uses_seven_days_and_then_the_cursor(session, greenhouse):
    jobs = _gh_jobs(p.greenhouse_job(4001, IN_WINDOW), p.greenhouse_job(4002, OLD))
    first = run_search(session, {GH: jobs})

    entry = _entry(first, greenhouse.key)
    assert first.status == "succeeded"
    assert (entry.window_start, entry.window_end) == (NOW - timedelta(days=7), NOW)
    assert (entry.fetched, entry.new_postings, entry.out_of_window) == (2, 1, 1)
    assert _state(session, greenhouse).last_success_window_end == NOW

    later = NOW + timedelta(hours=5)
    second = run_search(session, {GH: jobs}, at=later)
    entry = _entry(second, greenhouse.key)
    assert entry.window_start == NOW - timedelta(minutes=60)
    assert (entry.new_postings, entry.duplicates, entry.out_of_window) == (0, 1, 1)
    assert session.query(JobPosting).count() == 1
    assert _state(session, greenhouse).last_success_window_end == later


# --- CA-SEARCH-2: a failing source keeps its cursor ------------------------------------------


def test_failed_source_keeps_cursor_and_others_advance(session, greenhouse, lever):
    run = run_search(session, {GH: _gh_jobs(p.greenhouse_job(4001, IN_WINDOW)), LEVER: 500})

    assert run.status == "partial"
    assert _entry(run, lever.key).status == "failed"
    assert "HTTP 500" in _entry(run, lever.key).error
    assert _entry(run, lever.key).api_calls == 3  # bounded retries
    assert "Ficticia lever" in run.error_summary
    lever_state = _state(session, lever)
    assert lever_state.last_success_window_end is None
    assert lever_state.consecutive_failures == 1
    assert _state(session, greenhouse).last_success_window_end == NOW

    later = NOW + timedelta(hours=2)
    retry = run_search(session, {GH: _gh_jobs(), LEVER: [p.lever_job()]}, at=later)
    # The failed source covers its whole period again.
    assert _entry(retry, lever.key).window_start == later - timedelta(days=7)
    assert _entry(retry, lever.key).new_postings == 1
    assert _state(session, lever).consecutive_failures == 0


def test_all_sources_failing_fails_the_run(session, greenhouse):
    run = run_search(session, {GH: 503})
    assert run.status == "failed"
    assert run.totals["sources_failed"] == 1


# --- CA-SEARCH-3: custom periods never move cursors ------------------------------------------


def test_custom_period_does_not_move_cursors(session, greenhouse):
    run_search(session, {GH: _gh_jobs()})
    later = NOW + timedelta(hours=3)
    run = run_search(
        session,
        {GH: _gh_jobs(p.greenhouse_job(4002, OLD))},
        at=later,
        mode="custom",
        date_from=date(2026, 10, 25),
        date_to=date(2026, 11, 5),
    )
    entry = _entry(run, greenhouse.key)
    assert entry.window_start == datetime(2026, 10, 25, 3, 0, tzinfo=UTC)
    assert entry.new_postings == 1  # an old posting, inside the custom period
    assert _state(session, greenhouse).last_success_window_end == NOW


def test_custom_period_cannot_start_in_the_future(session, greenhouse):
    from app.core.errors import DomainValidationError

    with pytest.raises(DomainValidationError):
        searches(session).start(
            SearchRunIn(mode="custom", date_from=date(2027, 1, 1), date_to=date(2027, 1, 2))
        )


# --- CA-SEARCH-4 / 5: single active search and recovery --------------------------------------


def test_second_search_while_one_is_active_conflicts(session, greenhouse):
    active = searches(session).start(SearchRunIn())
    with pytest.raises(ConflictError) as error:
        searches(session).start(SearchRunIn())
    assert error.value.extra["active_run_id"] == str(active.id)


def test_run_without_heartbeat_is_interrupted_and_cursors_unchanged(session, greenhouse):
    stuck = searches(session).start(SearchRunIn())
    later = NOW + timedelta(minutes=5)

    assert searches(session, later).recover_interrupted() == 1
    session.expire_all()
    run = session.get(SearchRun, stuck.id)
    assert run.status == "interrupted"
    assert all(s.status == "skipped" for s in run.sources)
    assert _state(session, greenhouse) is None  # never advanced
    assert searches(session, later).start(SearchRunIn()).status == "queued"


def test_disabled_or_unknown_sources_are_rejected(session, greenhouse):
    from app.core.errors import DomainValidationError, NotFoundError

    with pytest.raises(NotFoundError):
        searches(session).start(SearchRunIn(sources=["no-existe"]))
    greenhouse.enabled = False
    session.flush()
    with pytest.raises(DomainValidationError):
        searches(session).start(SearchRunIn())


# --- source limits ---------------------------------------------------------------------------


def test_min_interval_skips_a_source_consulted_too_recently(session):
    remotive = _source(
        session, "remotive", "remotive", kind="feed", min_interval_hours=6, extra_lookback_hours=48
    )
    first = run_search(session, {REMOTIVE: {"jobs": [p.remotive_job()]}})
    entry = _entry(first, remotive.key)
    assert entry.window_start == NOW - timedelta(days=7, hours=48)
    assert entry.new_postings == 1

    again = run_search(session, {REMOTIVE: {"jobs": []}}, at=NOW + timedelta(hours=1))
    assert _entry(again, remotive.key).status == "skipped"
    assert again.status == "succeeded"
    assert _state(session, remotive).last_success_window_end == NOW


# --- CA-QUAL-3: closure by absence, and reposting --------------------------------------------


def test_posting_missing_from_two_snapshots_is_closed_and_can_reappear(session, greenhouse):
    a, b = p.greenhouse_job(4001, IN_WINDOW), p.greenhouse_job(4002, IN_WINDOW)
    run_search(session, {GH: _gh_jobs(a, b)})
    run_search(session, {GH: _gh_jobs(a)}, at=NOW + timedelta(hours=1))

    posting_b = session.query(JobPosting).filter_by(link_key="greenhouse:4002").one()
    assert (posting_b.status, posting_b.missing_snapshot_count) == ("open", 1)

    third = run_search(session, {GH: _gh_jobs(a)}, at=NOW + timedelta(hours=2))
    session.expire_all()
    assert _entry(third, greenhouse.key).closed == 1
    assert posting_b.status == "closed"
    assert posting_b.closed_at == NOW + timedelta(hours=2)
    discard = session.query(PostingDiscard).filter_by(job_posting_id=posting_b.id).one()
    assert (discard.reason, discard.rule_ref) == ("closed", "missing-2-snapshots")

    back = run_search(session, {GH: _gh_jobs(a, b)}, at=NOW + timedelta(hours=3))
    session.expire_all()
    assert _entry(back, greenhouse.key).reposted == 1
    assert (posting_b.status, posting_b.missing_snapshot_count) == ("open", 0)


def test_failed_snapshot_does_not_count_as_absence(session, greenhouse):
    a = p.greenhouse_job(4001, IN_WINDOW)
    run_search(session, {GH: _gh_jobs(a)})
    run_search(session, {GH: 500}, at=NOW + timedelta(hours=1))
    run_search(session, {GH: 500}, at=NOW + timedelta(hours=2))
    session.expire_all()
    posting = session.query(JobPosting).one()
    assert (posting.status, posting.missing_snapshot_count) == ("open", 0)


def test_changed_posting_is_updated_not_duplicated(session, greenhouse):
    run_search(session, {GH: _gh_jobs(p.greenhouse_job(4001, IN_WINDOW))})
    changed = p.greenhouse_job(4001, IN_WINDOW, title="Analista Funcional Senior")
    run = run_search(session, {GH: _gh_jobs(changed)}, at=NOW + timedelta(hours=1))
    assert _entry(run, greenhouse.key).updated == 1
    assert session.query(JobPosting).one().title == "Analista Funcional Senior"


# --- US-3.5: link verification ---------------------------------------------------------------


def test_link_check_closes_postings_whose_ats_returns_404(session, greenhouse):
    manual = DiscoveryService(session, clock=FixedClock(NOW), timezone=TZ)
    manual.import_manual(
        ManualImportIn(
            text=p.JOB_TEXT.replace("<p>", "").replace("</p>", "\n"),
            title="Analista Funcional",
            company="Otra Empresa Ficticia",
            url="https://boards.greenhouse.io/otraficticia/jobs/7777",
        )
    )
    checked = []

    def link(request):
        checked.append(str(request.url))
        return httpx2.Response(404)

    run = run_search(
        session,
        {GH: _gh_jobs(), "boards-api.greenhouse.io/v1/boards/otraficticia": link},
        check_links=True,
    )
    assert checked == ["https://boards-api.greenhouse.io/v1/boards/otraficticia/jobs/7777"]
    assert run.totals["links_invalid"] == 1
    posting = session.query(JobPosting).filter_by(link_key="greenhouse:7777").one()
    assert (posting.status, posting.link_status) == ("closed", "invalid")


# --- CA-SEARCH-6 and the REST API ------------------------------------------------------------


@pytest.fixture
def client(session):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    return app, TestClient(app)


def test_api_starts_a_search_and_reports_progress(session, client, greenhouse):
    app, http = client

    def launch_now(_tasks, run_id):
        SearchRunner(
            session,
            fetcher_factory=lambda: p.fake_fetcher(
                p.route({GH: _gh_jobs(p.greenhouse_job(4001, p_recent()))})
            ),
            check_links=False,
        ).run(run_id)

    app.dependency_overrides[get_launcher] = lambda: launch_now
    started = http.post("/api/v1/search-runs", json={})
    assert started.status_code == 202, started.text
    run_id = started.json()["id"]

    detail = http.get(f"/api/v1/search-runs/{run_id}").json()
    assert detail["status"] == "succeeded"
    [entry] = detail["sources"]
    assert entry["new_postings"] == 1 and entry["duration_ms"] is not None
    for key in ("new_postings", "updated", "duplicates", "discarded", "unconfirmed_date", "errors"):
        assert key in detail["totals"]
    assert http.get("/api/v1/search-runs").json()[0]["id"] == run_id


def p_recent() -> str:
    """A publication date inside the first window of a search run with the real clock."""
    return (datetime.now(UTC) - timedelta(days=1)).isoformat()


def test_api_conflict_returns_the_active_run_id(session, client, greenhouse):
    app, http = client
    app.dependency_overrides[get_launcher] = lambda: lambda _tasks, _run_id: None
    first = http.post("/api/v1/search-runs", json={})
    second = http.post("/api/v1/search-runs", json={})
    assert second.status_code == 409
    assert second.json()["active_run_id"] == first.json()["id"]


def test_api_validates_the_custom_period(client):
    _app, http = client
    response = http.post("/api/v1/search-runs", json={"mode": "custom", "date_from": "2026-12-01"})
    assert response.status_code == 422


def test_sources_api_manages_the_watchlist(session, client):
    _app, http = client
    created = http.post(
        "/api/v1/sources",
        json={"careers_url": "https://jobs.lever.co/ficticia", "label": "Ficticia"},
    )
    assert created.status_code == 201, created.text
    assert created.json()["key"] == "lever-ficticia"
    assert (
        http.post(
            "/api/v1/sources", json={"careers_url": "https://jobs.lever.co/ficticia"}
        ).status_code
        == 409
    )
    assert (
        http.post("/api/v1/sources", json={"careers_url": "https://example.test/jobs"}).status_code
        == 422
    )

    disabled = http.patch("/api/v1/sources/lever-ficticia", json={"enabled": False})
    assert disabled.json()["enabled"] is False
    assert http.patch("/api/v1/sources/lever-ficticia", json={"queries": ["qa"]}).status_code == 422
    assert http.patch("/api/v1/sources/manual", json={"enabled": False}).status_code == 422
    assert http.delete("/api/v1/sources/lever-ficticia").status_code == 204
    assert http.delete("/api/v1/sources/lever-ficticia").status_code == 404


def test_seed_examples_is_idempotent_and_used_sources_cannot_be_deleted(
    session, client, greenhouse
):
    _app, http = client
    first = http.post("/api/v1/sources/seed-examples").json()
    second = http.post("/api/v1/sources/seed-examples").json()
    assert len(first) == len(second) > 10
    queries = http.patch(
        "/api/v1/sources/getonbrd", json={"queries": [" analista qa ", "analista qa"]}
    )
    assert queries.json()["config"]["queries"] == ["analista qa"]

    run_search(session, {GH: _gh_jobs(p.greenhouse_job(4001, IN_WINDOW))}, sources=[greenhouse.key])
    response = http.delete(f"/api/v1/sources/{greenhouse.key}")
    assert response.status_code == 409
    assert "disable" in response.json()["detail"]


def test_same_title_twice_on_a_board_stays_two_postings(session, greenhouse):
    """Regression: a fingerprint match must not merge two distinct ATS postings."""
    run = run_search(
        session,
        {GH: _gh_jobs(p.greenhouse_job(4001, IN_WINDOW), p.greenhouse_job(4002, IN_WINDOW))},
    )
    assert _entry(run, greenhouse.key).new_postings == 2
    assert session.query(JobPosting).count() == 2


def test_long_location_and_long_ids_do_not_lose_the_posting(session):
    """Regression (real Himalayas data): 600+ chars of allowed countries, URL-like ids."""
    himalayas = _source(
        session, "himalayas", "himalayas", kind="search", queries=["po"], country="AR"
    )
    countries = [f"País Ficticio {i}" for i in range(60)] + ["Argentina"]
    guid = "https://himalayas.app/companies/ficticia/jobs/" + "x" * 250
    job = p.himalayas_job(
        guid=guid, locationRestrictions=countries, pubDate=int(NOW.timestamp()) - 3600
    )
    run = run_search(session, {"himalayas.app/jobs/api/search": {"jobs": [job], "limit": 20}})

    assert _entry(run, himalayas.key).errors == 0
    posting = session.query(JobPosting).one()
    assert posting.location.startswith("Argentina, País Ficticio 0")
    assert len(posting.location) <= 300 and posting.location.endswith("…")

    again = run_search(
        session,
        {"himalayas.app/jobs/api/search": {"jobs": [job], "limit": 20}},
        at=NOW + timedelta(hours=1),
    )
    assert _entry(again, himalayas.key).duplicates == 1  # the hashed id is stable


def test_items_that_fail_to_store_hold_the_cursor_back(session, greenhouse, monkeypatch):
    """Regression: a failed item must not end up behind the cursor (never read again)."""
    from sqlalchemy.exc import DataError

    real_ingest = DiscoveryService.ingest
    failed_at = datetime(2026, 12, 18, 15, 0, tzinfo=UTC)

    def flaky(self, source, adapter, item, search_run_id=None, candidate=None):
        if item.external_id == "4002":
            raise DataError("INSERT", {}, Exception("value too long"))
        return real_ingest(self, source, adapter, item, search_run_id, candidate)

    monkeypatch.setattr(DiscoveryService, "ingest", flaky)
    jobs = _gh_jobs(p.greenhouse_job(4001, IN_WINDOW), p.greenhouse_job(4002, IN_WINDOW))
    run = run_search(session, {GH: jobs})
    assert (_entry(run, greenhouse.key).new_postings, _entry(run, greenhouse.key).errors) == (1, 1)
    assert _state(session, greenhouse).last_success_window_end == failed_at

    monkeypatch.setattr(DiscoveryService, "ingest", real_ingest)
    retry = run_search(session, {GH: jobs}, at=NOW + timedelta(hours=1))
    assert _entry(retry, greenhouse.key).new_postings == 1  # read again and stored
    assert _state(session, greenhouse).last_success_window_end == NOW + timedelta(hours=1)
