"""Application Tracker, CSV export and search report against PostgreSQL.

Fictitious data only (see tests/matching_data.py).
"""

import csv
import io
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from app.core.errors import DomainValidationError, NotFoundError
from app.db import get_session
from app.main import create_app
from app.modules.dashboard.reports import ReportService
from app.modules.dashboard.schemas import OpportunityFilters
from app.modules.dashboard.service import DashboardService
from app.modules.discovery.models import JobPosting, JobSighting, SearchRun
from app.modules.discovery.schemas import ManualImportIn
from app.modules.discovery.service import DiscoveryService
from app.modules.matching.service import MatchingService
from app.modules.profile.schemas import ProfileImportFile
from app.modules.profile.service import ProfileService
from app.modules.tracker.schemas import ApplicationEventIn
from app.modules.tracker.service import TrackerService
from tests.matching_data import BA_DESCRIPTION, profile_dict

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
CLOCK = FixedClock(NOW)
CV = {
    "key": "cv-funcional",
    "label": "CV funcional",
    "file_path": "data/private/profile/cv/ficticio.pdf",
    "language": "es",
}


def add_posting(session, title: str, **fields) -> JobPosting:
    data = ManualImportIn(
        text=f"{title}\n\n{fields.pop('text', BA_DESCRIPTION)}",
        title=title,
        company=fields.pop("company", "Empresa Ejemplo"),
        location="Argentina",
        work_mode="remote",
        url=fields.pop("url", None),
    )
    result = DiscoveryService(session, clock=CLOCK).import_manual(data)
    posting = session.get(JobPosting, result.posting_id)
    posting.posted_at = NOW - timedelta(days=1)
    posting.date_confidence = "confirmed"
    session.flush()
    return posting


@pytest.fixture
def setup(session):
    data = ProfileImportFile.model_validate({"profile": profile_dict(), "cv_documents": [CV]})
    ProfileService(session, clock=CLOCK).import_file(data)
    items = {
        "a": add_posting(session, "Analista Funcional", url="https://empresa.example/jobs/1"),
        "b": add_posting(session, "=Analista de Negocio", company="Consultora Ficticia"),
    }
    MatchingService(session, clock=CLOCK).evaluate_pending()
    session.flush()
    return items


def tracker(session) -> TrackerService:
    return TrackerService(session, clock=CLOCK)


def test_nothing_recorded_means_new(session, setup):
    out = tracker(session).get(setup["a"].id)
    assert out.status == "new" and out.events == [] and out.updated_at is None
    assert "applied_pending" in out.allowed_next


def test_history_of_changes_notes_and_applied_date(session, setup):
    service = tracker(session)
    pid = setup["a"].id
    applied = NOW - timedelta(days=2)
    service.record(
        pid,
        ApplicationEventIn(
            status="applied_pending", occurred_at=applied, cv_key="cv-funcional", note="Por web"
        ),
    )
    service.record(pid, ApplicationEventIn(status="interviewing"))
    out = service.record(pid, ApplicationEventIn(status="interviewing", note="Segunda entrevista"))

    assert out.status == "interviewing"
    assert out.applied_at == applied and out.cv_used_key == "cv-funcional"
    assert [(e.position, e.kind, e.from_status, e.to_status) for e in out.events] == [
        (1, "change", "new", "applied_pending"),
        (2, "change", "applied_pending", "interviewing"),
        (3, "note", "interviewing", "interviewing"),
    ]
    assert out.events[0].note == "Por web" and out.events[0].occurred_at == applied


def test_invalid_moves_are_rejected_with_the_allowed_ones(session, setup):
    service = tracker(session)
    pid = setup["a"].id
    with pytest.raises(DomainValidationError) as err:
        service.record(pid, ApplicationEventIn(status="interviewing"))
    assert "applied_pending" in err.value.extra["allowed"]

    service.record(pid, ApplicationEventIn(status="applied_pending"))
    with pytest.raises(DomainValidationError):  # same status needs a note
        service.record(pid, ApplicationEventIn(status="applied_pending"))
    with pytest.raises(DomainValidationError):
        service.record(
            pid, ApplicationEventIn(status="rejected", occurred_at=NOW + timedelta(hours=1))
        )
    with pytest.raises(DomainValidationError):
        service.record(pid, ApplicationEventIn(status="rejected", cv_key="no-existe"))
    with pytest.raises(NotFoundError):
        service.record(uuid.UUID(int=0), ApplicationEventIn(status="no_application"))


def test_a_correction_is_recorded_and_clears_the_application(session, setup):
    service = tracker(session)
    pid = setup["a"].id
    service.record(pid, ApplicationEventIn(status="applied_pending", cv_key="cv-funcional"))
    service.record(pid, ApplicationEventIn(status="rejected"))
    with pytest.raises(DomainValidationError):
        service.record(pid, ApplicationEventIn(status="no_application"))

    out = service.record(
        pid,
        ApplicationEventIn(status="no_application", correction=True, note="Me equivoqué"),
    )
    assert out.status == "no_application" and out.events[-1].kind == "correction"
    assert out.applied_at is None and out.cv_used_key is None
    assert len(out.events) == 3  # the mistake stays in the history


def test_list_counts_and_dashboard_filter(session, setup):
    service = tracker(session)
    service.record(setup["a"].id, ApplicationEventIn(status="applied_pending"))

    listed = service.list_applications()
    assert [i.posting.title for i in listed.items] == ["Analista Funcional"]
    assert listed.counts["applied_pending"] == 1 and listed.counts["rejected"] == 0
    assert service.list_applications(["rejected"]).items == []

    dashboard = DashboardService(session, clock=CLOCK)
    applied = dashboard.opportunities(
        "active", OpportunityFilters(application_statuses=["applied_pending"])
    )
    assert [i.posting.title for i in applied.items] == ["Analista Funcional"]
    assert applied.items[0].application_status == "applied_pending"
    fresh = dashboard.opportunities("active", OpportunityFilters(application_statuses=["new"]))
    assert [i.posting.title for i in fresh.items] == ["=Analista de Negocio"]
    assert fresh.items[0].application_status == "new"


def test_csv_export_follows_filters_and_neutralizes_formulas(session, setup):
    tracker(session).record(setup["a"].id, ApplicationEventIn(status="applied_pending"))
    reports = ReportService(session, clock=CLOCK, timezone="America/Argentina/Buenos_Aires")

    text = reports.opportunities_csv("active", OpportunityFilters(), "recent")
    assert text.startswith("\ufeff")
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    header, body = rows[0], rows[1:]
    assert header[:2] == ["Empresa", "Puesto"] and len(body) == 2
    by_title = {r[1]: dict(zip(header, r, strict=True)) for r in body}
    assert "'=Analista de Negocio" in by_title  # would be a formula in Excel otherwise
    analyst = by_title["Analista Funcional"]
    assert analyst["Estado de candidatura"] == "Postulada/Pendiente"
    assert analyst["Fecha de publicación"] == "19/12/2026"
    assert analyst["Enlace original"].startswith("https://empresa.example/jobs/1")

    only_new = reports.opportunities_csv(
        "active", OpportunityFilters(application_statuses=["new"]), "recent"
    )
    assert len(list(csv.reader(io.StringIO(only_new.lstrip("\ufeff"))))) == 2


def test_search_report_is_escaped_and_saved_privately(session, setup, tmp_path):
    run = SearchRun(
        trigger="manual",
        mode="incremental",
        status="succeeded",
        created_at=NOW - timedelta(minutes=5),
        finished_at=NOW,
        totals={"new_postings": 2},
    )
    session.add(run)
    session.flush()
    setup["b"].title = "<script>alert(1)</script>"
    for posting in setup.values():
        sighting = session.query(JobSighting).filter_by(job_posting_id=posting.id).one()
        sighting.search_run_id = run.id
    session.flush()

    reports = ReportService(session, clock=CLOCK, reports_dir=tmp_path)
    html = reports.search_report(run.id)
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert 'href="https://empresa.example/jobs/1' in html
    assert "Completada" in html and "compatibilidad estimada" in html

    saved = reports.save_search_report(run.id)
    assert saved.path == f"data/private/reports/{saved.filename}"
    assert saved.filename.startswith("busqueda-20261220-") and saved.filename.endswith(".html")
    assert (tmp_path / saved.filename).read_text(encoding="utf-8") == html


def test_api_endpoints(session, setup):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    client = TestClient(app)
    pid = setup["a"].id

    assert client.get(f"/api/v1/applications/{pid}").json()["status"] == "new"
    response = client.post(f"/api/v1/applications/{pid}/events", json={"status": "applied_pending"})
    assert response.status_code == 200, response.text
    bad = client.post(f"/api/v1/applications/{pid}/events", json={"status": "new"})
    assert bad.status_code == 422 and "allowed" in bad.json()
    assert client.post(f"/api/v1/applications/{pid}/events", json={"x": 1}).status_code == 422
    assert client.get("/api/v1/applications", params={"status": "bogus"}).status_code == 422

    listed = client.get("/api/v1/opportunities", params={"application": "applied_pending"})
    assert listed.json()["total"] == 1

    exported = client.get("/api/v1/opportunities/export.csv", params={"q": "funcional"})
    assert exported.status_code == 200
    assert exported.headers["content-type"].startswith("text/csv")
    assert "attachment" in exported.headers["content-disposition"]

    missing = client.get(f"/api/v1/reports/searches/{pid}")
    assert missing.status_code == 404
