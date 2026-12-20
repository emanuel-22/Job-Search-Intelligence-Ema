"""Matching against PostgreSQL: persisted evaluations, freshness, filter discards, the API and
the assisted provider.

Covers CA-MATCH-1 (same inputs -> same stored score, no recomputation), CA-MATCH-2 (onsite
outside the zone -> excluded with a reason and a reversible discard), CA-EVAL-3 (invented
evidence or quotes are downgraded) and CA-PRIV-1 (no network calls). Fictitious data only.
"""

import json
import socket
from contextlib import contextmanager
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from app.core.errors import ConflictError
from app.db import get_session
from app.main import create_app
from app.modules.discovery import runner
from app.modules.discovery.models import JobPosting, PostingDiscard
from app.modules.discovery.schemas import ManualImportIn
from app.modules.discovery.service import DiscoveryService
from app.modules.matching.assisted import PACKAGE_VERSION, AssistedService
from app.modules.matching.models import Evaluation
from app.modules.matching.schemas import AssistedExportIn, AssistedImportIn
from app.modules.matching.service import MatchingService
from app.modules.profile.models import CVDocument
from app.modules.profile.schemas import ProfileDocument
from app.modules.profile.service import ProfileService
from tests.matching_data import BA_DESCRIPTION, profile_dict

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
CLOCK = FixedClock(NOW)


def matching(session) -> MatchingService:
    return MatchingService(session, clock=CLOCK)


def save_profile(session, **preferences) -> int:
    doc = ProfileDocument.model_validate(profile_dict(**preferences))
    return ProfileService(session, clock=CLOCK).save_document(doc).version


def add_posting(session, title: str, **fields) -> JobPosting:
    data = ManualImportIn(
        text=f"{title}\n\n{fields.pop('text', BA_DESCRIPTION)}",
        title=title,
        company=fields.pop("company", "Empresa Ejemplo"),
        location=fields.pop("location", "Argentina"),
        work_mode=fields.pop("work_mode", "remote"),
    )
    result = DiscoveryService(session, clock=CLOCK).import_manual(data)
    return session.get(JobPosting, result.posting_id)


@pytest.fixture
def setup(session):
    save_profile(session)
    session.add(
        CVDocument(
            key="ba-es",
            label="CV Analista",
            file_path="profile/cv/ba.docx",
            language="es",
            focus_tags=["business-analysis"],
        )
    )
    session.flush()
    good = add_posting(session, "Analista Funcional Semi Senior")
    onsite = add_posting(
        session, "Analista Funcional Presencial", work_mode="onsite", location="Rosario, Santa Fe"
    )
    return good, onsite


def test_evaluate_pending_stores_and_skips_current_evaluations(session, setup):
    good, _ = setup
    first = matching(session).evaluate_pending()
    assert (first.candidates, first.evaluated, first.current) == (2, 2, 0)

    stored = session.get(Evaluation, matching(session).repo.get(good.id).id)
    score = stored.score
    assert stored.extractor == "rules" and stored.status == "completed"
    assert stored.requirements and stored.requirements[0].position == 0

    # CA-MATCH-1: same posting content + same profile version -> nothing to recompute.
    second = matching(session).evaluate_pending()
    # Matching's own discards stay candidates (re-checked if preferences change).
    assert (second.candidates, second.evaluated, second.current) == (2, 0, 2)
    forced = matching(session).evaluate_pending(force=True, posting_ids=[good.id])
    assert forced.evaluated == 1
    assert matching(session).repo.get(good.id).score == score


def test_new_profile_version_makes_evaluations_stale(session, setup):
    good, _ = setup
    matching(session).evaluate_pending()
    save_profile(session, north_star=None)
    summary = matching(session).evaluate_pending(posting_ids=[good.id])
    assert summary.evaluated == 1 and summary.profile_version == 2


def test_excluded_posting_is_discarded_reversibly_and_user_decision_wins(session, setup):
    _, onsite = setup
    summary = matching(session).evaluate_pending()
    assert (summary.excluded, summary.discarded) == (1, 1)
    session.refresh(onsite)
    assert onsite.status == "discarded"
    discard = session.query(PostingDiscard).filter_by(job_posting_id=onsite.id).one()
    assert discard.reason == "filter_work_mode" and discard.rule_ref == "matching:filter_work_mode"
    assert "presencial" in discard.detail  # CA-MATCH-2: explicit reason

    # The user restores it: matching never discards it again for the same reason.
    DiscoveryService(session, clock=CLOCK).restore(onsite.id)
    again = matching(session).evaluate_pending(force=True)
    assert (again.discarded, again.kept_by_user) == (0, 1)
    session.refresh(onsite)
    assert onsite.status == "open"


def test_filter_discard_is_undone_when_preferences_change(session, setup):
    _, onsite = setup
    matching(session).evaluate_pending()
    save_profile(session, work_modes=["remote", "hybrid", "onsite"], allowed_locations=["Rosario"])
    summary = matching(session).evaluate_pending()
    assert summary.restored == 1
    session.refresh(onsite)
    assert onsite.status == "open"
    discard = session.query(PostingDiscard).filter_by(job_posting_id=onsite.id).one()
    assert discard.reverted_by == "rule"


def test_matching_requires_a_profile(session):
    with pytest.raises(ConflictError):
        matching(session).evaluate_pending()


def test_api_evaluate_detail_scores_and_ranking(session, setup):
    good, onsite = setup
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    client = TestClient(app)

    summary = client.post("/api/v1/matching/evaluate", json={})
    assert summary.status_code == 200, summary.text
    assert summary.json()["evaluated"] == 2

    detail = client.get(f"/api/v1/matching/postings/{good.id}").json()
    assert detail["status"] == "completed" and detail["current"] is True
    assert detail["recommended_cv"] == {"key": "ba-es", "label": "CV Analista"}
    met = [r for r in detail["requirements"] if r["verdict"] == "met" and r["evidence"]]
    assert met and met[0]["evidence"][0]["label"].startswith("Analista Funcional")

    excluded = client.get(f"/api/v1/matching/postings/{onsite.id}").json()
    assert excluded["priority"] == "excluded" and excluded["exclusions"]

    scores = client.get("/api/v1/matching/scores", params={"ids": [str(good.id)]}).json()
    assert [s["posting_id"] for s in scores] == [str(good.id)]

    ranking = client.get("/api/v1/matching/ranking").json()
    assert ranking["total"] == 1  # the excluded posting is discarded, not in the ranking
    assert ranking["items"][0]["posting"]["id"] == str(good.id)


def test_assisted_export_is_redacted_and_import_validates(session, setup):
    good, _ = setup
    service = matching(session)
    service.evaluate_pending()
    assisted = AssistedService(service)

    package = assisted.export(AssistedExportIn(limit=5))
    assert package.posting_ids == [good.id]
    for secret in ("Lucía Prueba", "lucia@example.com", "ACME Ficticia", "Universidad Imaginaria"):
        assert secret not in package.prompt
    assert "DATO NO CONFIABLE" in package.prompt and str(good.id) in package.prompt

    def req(text, quote, verdict, evidence, category="skill"):
        return {"text": text, "kind": "must", "category": category, "quote": quote,
                "verdict": verdict, "evidence": evidence}  # fmt: skip

    answer = {
        "package_version": PACKAGE_VERSION,
        "profile_version": package.profile_version,
        "evaluations": [
            {
                "posting_id": str(good.id),
                "requirements": [
                    req("Jira", "Experiencia con Jira y SQL", "met", ["exp-1"]),
                    req("Kotlin", "5 años de Kotlin", "met", ["exp-1"]),  # quote not in posting
                    req("Scrum", "Conocimiento de Scrum", "met", ["exp-9"]),  # invented evidence
                    req("SQL", "Jira y SQL", "partial", []),  # no evidence for a "partial"
                ],
            }
        ],
    }
    result = assisted.import_response(
        AssistedImportIn(tool="claude", response="```json\n" + json.dumps(answer) + "\n```")
    )
    assert result.degraded == 3 and not result.rejected
    stored = service.repo.get(good.id)
    assert stored.extractor == "assisted:claude"
    assert [r.verdict for r in stored.requirements] == ["met", "unknown", "unknown", "unknown"]
    assert stored.requirements[0].evidence == ["acme-ba"]  # alias mapped back to the real key
    assert all(r.degraded for r in stored.requirements[1:])

    # Still current for the same inputs: the rule engine does not overwrite it.
    assert service.evaluate_pending(posting_ids=[good.id]).current == 1

    # An answer for an older profile version is refused.
    save_profile(session, north_star=None)
    with pytest.raises(ConflictError):
        assisted.import_response(AssistedImportIn(tool="claude", response=json.dumps(answer)))


def test_no_network_calls_during_matching(session, setup, monkeypatch):
    """CA-PRIV-1: evaluation and the assisted provider never open a connection."""
    calls: list[object] = []

    def blocked(*args, **_kwargs):
        calls.append(args)
        raise AssertionError("network access attempted")

    monkeypatch.setattr(socket, "getaddrinfo", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    monkeypatch.setattr(socket.socket, "connect", blocked)
    service = matching(session)
    service.evaluate_pending(force=True)
    AssistedService(service).export(AssistedExportIn())
    assert calls == []


def test_post_run_hooks_run_after_a_search_and_failures_are_contained(session, monkeypatch):
    seen: list[str] = []

    @contextmanager
    def fake_session():
        yield session

    monkeypatch.setattr(runner, "get_sessionmaker", lambda: fake_session)
    monkeypatch.setattr(runner, "_post_run_hooks", [])

    def ok(_session):
        seen.append("ok")

    def broken(_session):
        raise RuntimeError("boom")

    runner.register_post_run_hook(broken)
    runner.register_post_run_hook(ok)
    runner.register_post_run_hook(ok)  # registered once
    runner._run_post_hooks()
    assert seen == ["ok"]
