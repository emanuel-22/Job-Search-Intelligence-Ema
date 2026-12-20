"""Discovery pipeline against PostgreSQL: dedup, updates, reposts, discards and the API.

Covers CA-QUAL-1 (same posting via equivalent links / two sources), CA-QUAL-2 (updates never
create a new posting), CA-QUAL-4 (non-job content discarded, reversibly) and CA-DATE-1
(postings without a verifiable date go to the "unverified" view). Fictitious data only.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.clock import FixedClock
from app.core.errors import ConflictError
from app.db import get_session
from app.main import create_app
from app.modules.discovery.models import JobPosting, Source
from app.modules.discovery.ports import ParseContext, RawItem
from app.modules.discovery.schemas import ManualImportIn, PostingCandidate
from app.modules.discovery.service import DiscoveryService

pytestmark = pytest.mark.integration

NOW = datetime(2026, 12, 19, 15, 0, tzinfo=UTC)
TZ = "America/Argentina/Buenos_Aires"
PAGE = (Path(__file__).parents[1] / "fixtures" / "postings" / "job_page_jsonld.html").read_text(
    encoding="utf-8"
)
JOB_TEXT = (
    "Analista Funcional\n"
    "Buscamos Analista Funcional para relevar requerimientos. "
    "Requisitos: 3 años de experiencia. Modalidad remota. Postulate enviando tu CV."
)


def service(session, now: datetime = NOW) -> DiscoveryService:
    return DiscoveryService(session, clock=FixedClock(now), timezone=TZ)


class FakeApiAdapter:
    """Stands in for an Iteration 3 API adapter: payload is already a structured candidate."""

    name = "fake_api"

    def parse(self, item: RawItem, ctx: ParseContext) -> PostingCandidate:
        return PostingCandidate.model_validate(item.payload)


@pytest.fixture
def api_source(session) -> Source:
    source = Source(key="fake-api", kind="snapshot", adapter="fake_api", label="API ficticia")
    session.add(source)
    session.flush()
    return source


def _api_item(**overrides) -> RawItem:
    payload = {
        "external_id": "A-1",
        "title": "Analista Funcional",
        "company": "Empresa Ficticia S.A.",
        "description": JOB_TEXT,
        "url": "https://boards.greenhouse.io/empresaficticia/jobs/4455667",
        "posted_at": "2026-12-15T12:00:00Z",
        "date_confidence": "confirmed",
        "date_source": "api_field",
        "structured": True,
    } | overrides
    return RawItem(payload=payload, external_id=payload["external_id"], url=payload["url"])


def _count(session) -> int:
    return session.query(JobPosting).count()


def test_new_posting_without_date_goes_to_unverified(session):
    svc = service(session)
    result = svc.import_manual(ManualImportIn(text=JOB_TEXT))
    assert result.outcome == "new"
    listing = svc.list_postings("unverified")
    assert [i.id for i in listing.items] == [result.posting_id]
    assert listing.counts == {"active": 0, "unverified": 1, "discarded": 0}


def test_equivalent_links_produce_one_posting_and_two_sightings(session):
    svc = service(session)
    first = svc.import_manual(
        ManualImportIn(
            text=JOB_TEXT,
            url="https://jobs.lever.co/ficticia/0b1c2d3e-0000-4000-8000-000000000009?lever-source=LinkedIn",
        )
    )
    second = svc.import_manual(
        ManualImportIn(
            text=JOB_TEXT + " (copiado de otro sitio)",
            url="https://jobs.lever.co/ficticia/0b1c2d3e-0000-4000-8000-000000000009/apply",
        )
    )
    assert second.posting_id == first.posting_id
    assert second.matched_by == "link"
    assert _count(session) == 1
    assert len(svc.get_posting(first.posting_id).sightings) == 2


def test_same_posting_from_two_sources_is_deduplicated(session, api_source):
    svc = service(session)
    from_api = svc.ingest(api_source, FakeApiAdapter(), _api_item())
    from_user = svc.import_manual(ManualImportIn(html=PAGE))  # same Greenhouse job id
    assert from_user.posting_id == from_api.posting_id
    detail = svc.get_posting(from_api.posting_id)
    assert {s.source_key for s in detail.sightings} == {"fake-api", "manual"}
    # The user's copy only fills gaps; it never overwrites what the posting's own source said.
    assert detail.title == "Analista Funcional"
    assert detail.salary_currency == "USD"


def test_second_manual_paste_only_fills_gaps(session):
    svc = service(session)
    url = "https://jobs.lever.co/ficticia/0b1c2d3e-0000-4000-8000-000000000010"
    first = svc.import_manual(ManualImportIn(text=JOB_TEXT, url=url))
    again = svc.import_manual(
        ManualImportIn(text="Copia corta", url=url + "/apply", company="Empresa Ficticia")
    )
    assert (again.posting_id, again.outcome) == (first.posting_id, "updated")
    detail = svc.get_posting(first.posting_id)
    assert (detail.title, detail.company) == ("Analista Funcional", "Empresa Ficticia")
    assert detail.description == JOB_TEXT


def test_fingerprint_matches_same_company_title_and_place(session):
    svc = service(session)
    a = svc.import_manual(ManualImportIn(text=JOB_TEXT, company="Empresa Ficticia S.A."))
    b = svc.import_manual(
        ManualImportIn(text=JOB_TEXT + " Más detalles.", company="EMPRESA FICTICIA SA")
    )
    assert (b.posting_id, b.matched_by) == (a.posting_id, "fingerprint")


def test_same_text_twice_without_link_or_company_is_one_posting(session):
    svc = service(session)
    a = svc.import_manual(ManualImportIn(text=JOB_TEXT))
    b = svc.import_manual(ManualImportIn(text=JOB_TEXT, origin="otra fuente"))
    assert (b.posting_id, b.outcome, b.matched_by) == (a.posting_id, "unchanged", "content")


def test_content_change_updates_but_does_not_create(session, api_source):
    svc = service(session)
    first = svc.ingest(api_source, FakeApiAdapter(), _api_item())
    later = service(session, NOW + timedelta(hours=5))
    changed = later.ingest(
        api_source,
        FakeApiAdapter(),
        _api_item(
            description=JOB_TEXT + " Salario USD 2.000 mensuales.",
            source_updated_at="2026-12-19T18:00:00Z",
        ),
    )
    assert (changed.posting_id, changed.outcome, changed.matched_by) == (
        first.posting_id,
        "updated",
        "external_id",
    )
    detail = later.get_posting(first.posting_id)
    assert detail.salary_min == 2000
    assert detail.posted_at == datetime(2026, 12, 15, 12, 0, tzinfo=UTC)  # not a new posting
    assert detail.reposted_at is None
    assert _count(session) == 1


def test_identical_sighting_is_unchanged(session, api_source):
    svc = service(session)
    svc.ingest(api_source, FakeApiAdapter(), _api_item())
    again = svc.ingest(api_source, FakeApiAdapter(), _api_item())
    assert again.outcome == "unchanged"


def test_newer_confirmed_publication_date_is_a_repost(session, api_source):
    svc = service(session)
    first = svc.ingest(api_source, FakeApiAdapter(), _api_item())
    repost = svc.ingest(api_source, FakeApiAdapter(), _api_item(posted_at="2026-12-19T09:00:00Z"))
    assert repost.outcome == "reposted"
    detail = svc.get_posting(first.posting_id)
    assert detail.reposted_at == datetime(2026, 12, 19, 9, 0, tzinfo=UTC)
    assert detail.posted_at == datetime(2026, 12, 15, 12, 0, tzinfo=UTC)


def test_better_date_confidence_upgrades_without_repost(session, api_source):
    svc = service(session)
    manual = svc.import_manual(ManualImportIn(html=PAGE.replace('"datePosted": "2026-12-15",', "")))
    assert svc.get_posting(manual.posting_id).date_confidence == "unknown"
    upgraded = svc.ingest(api_source, FakeApiAdapter(), _api_item())
    assert upgraded.posting_id == manual.posting_id
    detail = svc.get_posting(manual.posting_id)
    assert (detail.date_confidence, detail.reposted_at) == ("confirmed", None)


def test_non_job_content_is_discarded_and_can_be_restored(session):
    svc = service(session)
    result = svc.import_manual(ManualImportIn(text="Feliz año nuevo a toda la comunidad."))
    assert (result.outcome, result.discard_reason) == ("discarded", "not_a_job")
    assert svc.list_postings("discarded").total == 1

    restored = svc.restore(result.posting_id)
    assert restored.status == "open"
    assert restored.discards[0].reverted_at == NOW
    assert svc.list_postings("discarded").total == 0
    with pytest.raises(ConflictError):
        svc.restore(result.posting_id)


def test_real_posting_replaces_content_rejected_by_a_rule(session):
    svc = service(session)
    url = "https://jobs.lever.co/ficticia/0b1c2d3e-0000-4000-8000-000000000011"
    fragment = svc.import_manual(ManualImportIn(text="Mirá esto", url=url))
    assert fragment.discard_reason == "not_a_job"
    full = svc.import_manual(ManualImportIn(text=JOB_TEXT, url=url))
    assert (full.posting_id, full.outcome, full.discard_reason) == (
        fragment.posting_id,
        "updated",
        None,
    )
    detail = svc.get_posting(full.posting_id)
    assert (detail.status, detail.title) == ("open", "Analista Funcional")


def test_manual_discard_survives_new_sightings(session):
    svc = service(session)
    url = "https://boards.greenhouse.io/ficticia/jobs/777"
    result = svc.import_manual(ManualImportIn(text=JOB_TEXT, url=url))
    svc.discard(result.posting_id)
    again = svc.import_manual(ManualImportIn(text=JOB_TEXT + " Actualizado.", url=url))
    assert (again.posting_id, again.discard_reason) == (result.posting_id, "manual")


def test_closed_text_is_recorded_as_closed(session):
    svc = service(session)
    result = svc.import_manual(ManualImportIn(text=JOB_TEXT + " Esta búsqueda ha finalizado."))
    assert result.discard_reason == "closed"
    detail = svc.get_posting(result.posting_id)
    assert (detail.status, detail.closed_at) == ("closed", NOW)


def test_manual_discard_is_reversible(session):
    svc = service(session)
    result = svc.import_manual(ManualImportIn(text=JOB_TEXT))
    discarded = svc.discard(result.posting_id, "No me interesa la industria")
    assert (discarded.status, discarded.discard_reason) == ("discarded", "manual")
    with pytest.raises(ConflictError):
        svc.discard(result.posting_id)
    assert svc.restore(result.posting_id).status == "open"


def test_api_import_list_and_discard_round_trip(session):
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    client = TestClient(app)

    created = client.post("/api/v1/postings/import", json={"html": PAGE, "origin": "Portal"})
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["outcome"] == "new"

    listing = client.get("/api/v1/postings", params={"view": "active", "q": "funcional"}).json()
    assert [i["id"] for i in listing["items"]] == [body["posting_id"]]
    assert listing["items"][0]["work_mode"] == "hybrid"

    batch = client.post(
        "/api/v1/postings/import-batch",
        json={"items": [{"html": PAGE}, {"text": "Hola, ¿cómo están?"}]},
    )
    assert [r["outcome"] for r in batch.json()] == ["unchanged", "discarded"]

    discarded = client.post(f"/api/v1/postings/{body['posting_id']}/discard", json={})
    assert discarded.json()["discard_reason"] == "manual"
    assert client.post(f"/api/v1/postings/{body['posting_id']}/discard").status_code == 409

    assert client.post("/api/v1/postings/import", json={}).status_code == 422
    assert client.get(f"/api/v1/postings/{'0' * 8}-0000-0000-0000-{'0' * 12}").status_code == 404
