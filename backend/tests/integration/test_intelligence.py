"""Career Intelligence aggregates against PostgreSQL. Fictitious data only."""

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from app.db import get_session
from app.main import create_app
from app.modules.discovery.schemas import ManualImportIn
from app.modules.discovery.service import DiscoveryService
from app.modules.intelligence.service import IntelligenceService
from app.modules.matching.service import MatchingService
from app.modules.profile.schemas import ProfileDocument
from app.modules.profile.service import ProfileService
from tests.matching_data import BA_DESCRIPTION, profile_dict

pytestmark = pytest.mark.integration

CLOCK = FixedClock(datetime(2026, 12, 20, 12, 0, tzinfo=UTC))

DEV_DESCRIPTION = """Desarrollador Backend

Requisitos:
- 5+ años de experiencia con Go y Kubernetes
- Experiencia con Kafka y SQL
"""


def add(session, title, text=BA_DESCRIPTION, **fields):
    DiscoveryService(session, clock=CLOCK).import_manual(
        ManualImportIn(
            text=f"{title}\n\n{text}",
            title=title,
            company=fields.get("company", f"Empresa {title}"),
            location=fields.get("location", "Argentina"),
            work_mode=fields.get("work_mode", "remote"),
        )
    )


@pytest.fixture
def analyzed(session):
    ProfileService(session, clock=CLOCK).save_document(
        ProfileDocument.model_validate(profile_dict())
    )
    add(session, "Analista Funcional")
    add(session, "Analista de Negocio", work_mode="hybrid", location="CABA, Argentina")
    add(session, "Desarrollador Backend Go", text=DEV_DESCRIPTION)
    # Excluded by a hard filter (onsite outside the allowed zone): not analyzed.
    add(session, "Analista Presencial", work_mode="onsite", location="Rosario, Santa Fe")
    MatchingService(session, clock=CLOCK).evaluate_pending()
    # Imported after the evaluation: still unscored.
    add(session, "Analista sin evaluar", company="Otra Empresa")
    session.flush()


def test_population_counts_only_analyzed_postings(session, analyzed):
    out = IntelligenceService(session).summary()
    assert (out.analyzed, out.excluded, out.unscored) == (3, 0, 1)
    assert out.profile_versions == [1]

    everything = IntelligenceService(session).summary(scope="all")
    # The excluded posting was discarded: it only appears with scope "all", and still is
    # not part of the aggregates (CA-INTEL-1).
    assert (everything.analyzed, everything.excluded) == (3, 1)


def test_skills_are_counted_once_per_posting(session, analyzed):
    out = IntelligenceService(session).summary()
    by_skill = {s.skill: s for s in out.skills}
    sql = by_skill["SQL"]
    assert sql.postings == 3 and sql.share == 1.0 and sql.must == 3 and sql.met == 3
    assert [s.postings for s in out.skills] == sorted(
        (s.postings for s in out.skills), reverse=True
    )
    assert all(s.postings <= out.analyzed for s in out.skills)


def test_gaps_and_partial_requirements(session, analyzed):
    out = IntelligenceService(session).summary()
    gaps = {g.label: g for g in out.gaps}
    assert gaps["Power BI"].postings == 2 and gaps["Power BI"].must == 0  # "deseable"
    assert gaps["Kubernetes"].postings == 1 and gaps["Kubernetes"].must == 1
    # A requirement without a dictionary skill is grouped by its text (and keeps its category).
    assert gaps["5+ años de experiencia en Kubernetes"].category == "experience"
    assert all(g.postings <= out.analyzed for g in out.gaps + out.to_improve)
    assert "Power BI" not in {g.label for g in out.to_improve}


def test_roles_and_work_modes(session, analyzed):
    out = IntelligenceService(session).summary()
    first = out.roles[0]
    assert first.role_family == "business_analysis" and first.postings == 2
    assert first.label != "business_analysis"  # a readable label from the matching config
    # Every role here has fewer than 3 postings: still ordered by average among themselves.
    scores = [r.avg_score for r in out.roles if r.role_family and r.avg_score is not None]
    assert scores == sorted(scores, reverse=True)

    modes = {w.work_mode: w for w in out.work_modes}
    assert modes["remote"].postings == 2 and modes["hybrid"].postings == 1
    assert "onsite" not in modes
    assert round(sum(w.share for w in out.work_modes), 2) == 1.0


def test_limit_and_api(session, analyzed):
    assert len(IntelligenceService(session).summary(limit=1).skills) == 1

    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    client = TestClient(app)
    response = client.get("/api/v1/intelligence", params={"scope": "all", "limit": 5})
    assert response.status_code == 200, response.text
    assert response.json()["analyzed"] == 3
    assert client.get("/api/v1/intelligence", params={"limit": 0}).status_code == 422
    assert client.get("/api/v1/intelligence", params={"scope": "x"}).status_code == 422


def test_empty_database(session):
    out = IntelligenceService(session).summary()
    assert out.analyzed == 0 and out.skills == [] and out.roles == [] and out.work_modes == []
