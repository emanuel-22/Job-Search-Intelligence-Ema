"""Saved-page extraction (JSON-LD), the manual adapter and the pure `prepare` step."""

from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from app.modules.discovery.adapters.manual import ManualAdapter
from app.modules.discovery.html_extract import extract_page, html_to_text
from app.modules.discovery.pipeline import prepare
from app.modules.discovery.ports import ParseContext, RawItem
from app.modules.discovery.schemas import ManualImportIn, PostingCandidate

PAGE = (Path(__file__).parents[1] / "fixtures" / "postings" / "job_page_jsonld.html").read_text(
    encoding="utf-8"
)
CTX = ParseContext(
    now=datetime(2026, 12, 19, 15, 0, tzinfo=UTC),
    timezone=ZoneInfo("America/Argentina/Buenos_Aires"),
)


def _parse(**fields) -> PostingCandidate:
    payload = ManualImportIn(**fields).model_dump(mode="json", exclude_none=True)
    return ManualAdapter().parse(RawItem(payload=payload), CTX)


def test_extract_page_reads_json_ld_inside_graph_and_skips_scripts():
    page = extract_page(PAGE)
    assert [p["title"] for p in page.job_postings] == ["Analista Funcional Semi Senior"]
    assert "Texto visible de la página." in page.text
    assert "tracking" not in page.text and "color" not in page.text


def test_html_to_text_keeps_block_structure():
    assert html_to_text("<p>Uno</p><ul><li>Dos</li></ul>") == "Uno\n\nDos"


def test_saved_page_uses_structured_data_with_confirmed_date():
    candidate = _parse(html=PAGE)
    assert candidate.structured
    assert candidate.title == "Analista Funcional Semi Senior"
    assert candidate.company == "Empresa Ficticia S.A."
    assert candidate.external_id == "EF-1234"
    assert candidate.location == "Ciudad Ficticia, AR"
    assert (candidate.salary_min, candidate.salary_max) == (Decimal("1800"), Decimal("2500"))
    assert (candidate.salary_currency, candidate.salary_period) == ("USD", "monthly")
    assert candidate.date_confidence == "confirmed"
    assert candidate.posted_at == datetime(2026, 12, 15, 3, 0, tzinfo=UTC)
    assert "relevar requerimientos" in candidate.description
    assert "<b>" not in candidate.description


def test_user_fields_override_extracted_ones():
    candidate = _parse(html=PAGE, title="Título corregido", company="Otra Empresa")
    assert (candidate.title, candidate.company) == ("Título corregido", "Otra Empresa")
    assert candidate.date_confidence == "confirmed"  # the user did not touch the date


def test_pasted_text_with_relative_date_is_estimated():
    candidate = _parse(text="Scrum Master\nPublicado hace 2 días\nBuscamos Scrum Master.")
    assert candidate.title == "Scrum Master"
    assert candidate.date_confidence == "estimated"
    assert candidate.date_source == "relative_text"


def test_date_typed_by_the_user_is_estimated():
    candidate = _parse(text="Scrum Master", posted_on="2026-12-10")
    assert (candidate.date_confidence, candidate.date_source) == ("estimated", "user_input")


def test_text_without_date_is_unknown():
    assert _parse(text="Scrum Master").date_confidence == "unknown"


def test_prepare_reads_missing_fields_from_the_text():
    candidate = PostingCandidate(
        title="Business Analyst Ssr",
        company="Empresa Ficticia S.A.",
        description=(
            "Modalidad remota. Salario USD 2.000 - 2.500 mensuales. "
            "Postulate en https://jobs.lever.co/ficticia/0b1c2d3e-0000-4000-8000-000000000003 "
            "o escribí a talento@ficticia.example"
        ),
    )
    p = prepare(candidate)
    assert p.work_mode == "remote"
    assert (p.salary_min, p.salary_currency, p.salary_period) == (Decimal("2000"), "USD", "monthly")
    assert p.link_key == "lever:ficticia/0b1c2d3e-0000-4000-8000-000000000003"
    assert p.apply_email == "talento@ficticia.example"
    assert p.apply_channel == "external_url"
    assert p.seniority == "semi-senior"
    assert p.company_normalized == "empresa ficticia"


def test_prepare_is_deterministic():
    candidate = PostingCandidate(title="QA Analyst", description="Remote")
    assert prepare(candidate) == prepare(candidate)


def test_linkedin_easy_apply_is_a_platform_channel():
    p = prepare(PostingCandidate(title="QA", url="https://www.linkedin.com/jobs/view/4012345678"))
    assert (p.apply_channel, p.link_key) == ("platform", "linkedin:4012345678")
