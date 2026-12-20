"""Dashboard queries against PostgreSQL: filters, ordering, paging, tab counts and the summary.

Fictitious data only. Postings are imported manually and their date is marked as confirmed
where a test needs them in the "active" tab (manual dates are "estimated" by design).
"""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from app.db import get_session
from app.main import create_app
from app.modules.dashboard.schemas import OpportunityFilters
from app.modules.dashboard.service import DashboardService
from app.modules.discovery.models import JobPosting, JobSighting, SearchRun
from app.modules.discovery.schemas import ManualImportIn
from app.modules.discovery.service import DiscoveryService
from app.modules.matching.service import MatchingService
from app.modules.profile.schemas import ProfileDocument
from app.modules.profile.service import ProfileService
from tests.matching_data import BA_DESCRIPTION, profile_dict

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
CLOCK = FixedClock(NOW)

DEV_DESCRIPTION = """Desarrollador Backend

Requisitos:
- 5+ años de experiencia con Go y Kubernetes
- Experiencia con Kafka
"""


def add_posting(session, title: str, days_ago: int, **fields) -> JobPosting:
    data = ManualImportIn(
        text=f"{title}\n\n{fields.pop('text', BA_DESCRIPTION)}",
        title=title,
        company=fields.pop("company", "Empresa Ejemplo"),
        location=fields.pop("location", "Argentina"),
        work_mode=fields.pop("work_mode", "remote"),
    )
    result = DiscoveryService(session, clock=CLOCK).import_manual(data)
    posting = session.get(JobPosting, result.posting_id)
    posting.posted_at = NOW - timedelta(days=days_ago)
    posting.date_confidence = fields.pop("date_confidence", "confirmed")
    session.flush()
    return posting


@pytest.fixture
def postings(session):
    doc = ProfileDocument.model_validate(profile_dict())
    ProfileService(session, clock=CLOCK).save_document(doc)
    items = {
        "ba": add_posting(session, "Analista Funcional Semi Senior", days_ago=3),
        "hybrid": add_posting(
            session,
            "Analista de Negocio",
            days_ago=1,
            work_mode="hybrid",
            location="CABA, Argentina",
            company="Consultora Ficticia",
        ),
        "dev": add_posting(session, "Desarrollador Backend Go", days_ago=0, text=DEV_DESCRIPTION),
        "onsite": add_posting(
            session,
            "Analista Presencial",
            days_ago=2,
            work_mode="onsite",
            location="Rosario, Santa Fe",
        ),
        "unverified": add_posting(
            session, "Analista Funcional Junior", days_ago=5, date_confidence="estimated"
        ),
    }
    MatchingService(session, clock=CLOCK).evaluate_pending()
    session.flush()
    return items


def dashboard(session) -> DashboardService:
    return DashboardService(session, clock=CLOCK)


def titles(result) -> list[str]:
    return [item.posting.title for item in result.items]


def test_recent_order_and_counts_per_tab(session, postings):
    result = dashboard(session).opportunities("active")
    # The onsite posting outside the allowed zone was discarded by matching (CA-MATCH-2).
    assert titles(result) == [
        "Desarrollador Backend Go",
        "Analista de Negocio",
        "Analista Funcional Semi Senior",
    ]
    assert result.counts == {"active": 3, "unverified": 1, "discarded": 1}
    assert all(item.evaluation is not None for item in result.items)
    assert all(item.evaluation.current for item in result.items)


def test_fit_order_puts_the_best_score_first(session, postings):
    result = dashboard(session).opportunities("active", sort="fit")
    scores = [item.evaluation.score for item in result.items]
    assert scores == sorted(scores, reverse=True)
    assert result.items[-1].posting.title == "Desarrollador Backend Go"


def test_filters_combine_and_counts_follow_them(session, postings):
    service = dashboard(session)
    hybrid = service.opportunities("active", OpportunityFilters(work_modes=["hybrid"]))
    assert titles(hybrid) == ["Analista de Negocio"]
    assert hybrid.counts["active"] == 1 and hybrid.counts["unverified"] == 0

    by_text = service.opportunities("active", OpportunityFilters(query="consultora"))
    assert titles(by_text) == ["Analista de Negocio"]

    dev_score = next(
        i.evaluation.score for i in service.opportunities("active").items if "Go" in i.posting.title
    )
    above = service.opportunities("active", OpportunityFilters(min_score=int(dev_score) + 1))
    assert "Desarrollador Backend Go" not in titles(above) and above.total == 2

    discarded = service.opportunities("discarded", OpportunityFilters(priorities=["excluded"]))
    assert titles(discarded) == ["Analista Presencial"]
    assert discarded.items[0].posting.discard_reason == "filter_work_mode"


def test_unscored_priority_and_source_filters(session, postings):
    fresh = add_posting(session, "Analista sin evaluar", days_ago=0)
    service = dashboard(session)

    unscored = service.opportunities("active", OpportunityFilters(priorities=["unscored"]))
    assert titles(unscored) == ["Analista sin evaluar"]
    assert unscored.items[0].evaluation is None

    manual = service.opportunities("active", OpportunityFilters(source="manual"))
    assert fresh.id in [i.posting.id for i in manual.items]
    assert service.opportunities("active", OpportunityFilters(source="greenhouse")).total == 0


def test_paging(session, postings):
    service = dashboard(session)
    first = service.opportunities("active", limit=2, offset=0)
    second = service.opportunities("active", limit=2, offset=2)
    assert first.total == second.total == 3
    assert len(first.items) == 2 and len(second.items) == 1
    assert not set(titles(first)) & set(titles(second))


def test_summary_and_run_filter(session, postings):
    run = SearchRun(
        trigger="manual",
        mode="incremental",
        status="succeeded",
        finished_at=NOW,
        totals={"new_postings": 2},
    )
    session.add(run)
    session.flush()
    for key in ("ba", "dev"):
        sighting = session.query(JobSighting).filter_by(job_posting_id=postings[key].id).one()
        sighting.search_run_id = run.id
    session.flush()

    summary = dashboard(session).summary()
    assert summary.open_total == 4  # the onsite one is discarded
    assert summary.last_run is not None and summary.last_run.id == run.id
    assert summary.last_run.new_postings == 2
    assert sum(summary.last_run.open_by_priority.values()) == 2

    brought = dashboard(session).opportunities("active", OpportunityFilters(run_id=run.id))
    assert sorted(titles(brought)) == ["Analista Funcional Semi Senior", "Desarrollador Backend Go"]


def test_summary_without_searches(session, postings):
    summary = dashboard(session).summary()
    assert summary.last_run is None
    assert summary.open_total == 4


def test_api_parses_repeated_filters(session, postings):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    client = TestClient(app)

    response = client.get(
        "/api/v1/opportunities",
        params={"work_mode": ["hybrid", "remote"], "sort": "fit", "limit": 2},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 3 and len(body["items"]) == 2 and body["limit"] == 2
    assert body["items"][0]["evaluation"]["score"] >= body["items"][1]["evaluation"]["score"]

    assert client.get("/api/v1/opportunities", params={"priority": "bogus"}).status_code == 422
    assert client.get("/api/v1/opportunities", params={"min_score": 101}).status_code == 422
    assert client.get("/api/v1/opportunities/summary").status_code == 200
