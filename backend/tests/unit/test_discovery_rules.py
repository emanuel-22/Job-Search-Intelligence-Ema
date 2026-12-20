"""Deterministic discovery rules: links, normalization, salary, dates and content quality."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.modules.discovery.dates import at_local_midnight, parse_iso, parse_relative
from app.modules.discovery.normalize import (
    detect_seniority,
    detect_work_mode,
    normalize_company,
    normalize_location,
    normalize_title,
    parse_salary,
)
from app.modules.discovery.quality import assess
from app.modules.discovery.schemas import PostingCandidate
from app.modules.discovery.urls import canonicalize, is_platform_url

BA = ZoneInfo("America/Argentina/Buenos_Aires")
NOW = datetime(2026, 12, 19, 15, 0, tzinfo=UTC)


# --- links -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("a", "b"),
    [
        (
            "https://boards.greenhouse.io/acme/jobs/123?utm_source=linkedin",
            "https://job-boards.greenhouse.io/acme/jobs/123",
        ),
        (
            "https://boards.greenhouse.io/acme/jobs/123",
            "https://www.acme.example/careers?gh_jid=123",
        ),
        (
            "https://jobs.lever.co/acme/0b1c2d3e-0000-4000-8000-000000000001/apply?lever-source=x",
            "https://jobs.lever.co/ACME/0b1c2d3e-0000-4000-8000-000000000001",
        ),
        (
            "https://jobs.ashbyhq.com/acme/0b1c2d3e-0000-4000-8000-000000000002/application",
            "https://jobs.ashbyhq.com/acme/0b1c2d3e-0000-4000-8000-000000000002",
        ),
        (
            "https://ar.linkedin.com/jobs/view/analista-funcional-at-acme-4012345678?trk=abc",
            "https://www.linkedin.com/jobs/search/?currentJobId=4012345678&keywords=x",
        ),
        (
            "HTTP://WWW.Example.com/jobs/42/?ref=newsletter&b=2&a=1#apply",
            "https://example.com/jobs/42?a=1&b=2",
        ),
    ],
)
def test_equivalent_links_share_a_key(a, b):
    assert canonicalize(a).link_key == canonicalize(b).link_key


def test_ats_link_key_and_canonical_url():
    identity = canonicalize("https://job-boards.greenhouse.io/Acme/jobs/123?gh_src=x")
    assert identity.link_key == "greenhouse:123"
    assert identity.canonical_url == "https://boards.greenhouse.io/acme/jobs/123"


def test_different_postings_have_different_keys():
    assert (
        canonicalize("https://example.com/jobs/1").link_key
        != canonicalize("https://example.com/jobs/2").link_key
    )


@pytest.mark.parametrize("value", [None, "", "not a url", "ftp://example.com/x", "mailto:a@b.c"])
def test_non_http_links_have_no_identity(value):
    assert canonicalize(value) is None


def test_platform_urls():
    assert is_platform_url("https://ar.linkedin.com/jobs/view/1")
    assert not is_platform_url("https://boards.greenhouse.io/acme/jobs/1")


# --- normalization ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Empresa Ficticia S.A.", "empresa ficticia"),
        ("Empresa Ficticia S. A.", "empresa ficticia"),
        ("ACME, Inc.", "acme"),
        ("Acme Argentina S.R.L.", "acme argentina"),
        ("Compañía Ñandú SAS", "compania nandu"),
        ("SA", "sa"),  # a name that is only a suffix is kept
    ],
)
def test_normalize_company(raw, expected):
    assert normalize_company(raw) == expected


def test_normalize_title_folds_and_drops_gender_markers():
    assert normalize_title("Analista Funcional (m/f/d) – Ssr.") == "analista funcional ssr"


@pytest.mark.parametrize(
    ("title", "level"),
    [
        ("Analista Funcional Semi Senior", "semi-senior"),
        ("Desarrollador/a SSR Python", "semi-senior"),
        ("Sr. Business Analyst", "senior"),
        ("Junior QA Tester", "junior"),
        ("Tech Lead Backend", "lead"),
        ("Scrum Master", None),
    ],
)
def test_detect_seniority(title, level):
    assert detect_seniority(title) == level


@pytest.mark.parametrize(
    ("text", "mode"),
    [
        ("Modalidad 100% remota", "remote"),
        ("Remote - LATAM", "remote"),
        ("Esquema híbrido: 2 días en oficina", "hybrid"),
        ("Trabajo presencial en planta", "onsite"),
        ("No es remoto, es presencial", "onsite"),
        ("Remoto o presencial según el candidato", "unknown"),
        ("Sin información de modalidad", "unknown"),
    ],
)
def test_detect_work_mode(text, mode):
    assert detect_work_mode(text) == mode


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Capital Federal, Buenos Aires", "caba"),
        ("CABA", "caba"),
        ("Remote (Worldwide)", "remote"),
        ("Córdoba, Argentina", "cordoba argentina"),
        (None, None),
    ],
)
def test_normalize_location(raw, expected):
    assert normalize_location(raw) == expected


@pytest.mark.parametrize(
    ("text", "minimum", "maximum", "currency", "period"),
    [
        ("Salario: USD 2.000 - 3.000 mensuales", "2000", "3000", "USD", "monthly"),
        ("Ofrecemos ARS 2.800.000 brutos por mes", "2800000", None, "ARS", "monthly"),
        ("Rango 2,8 millones ARS", "2800000", None, "ARS", None),
        ("USD 3k-4k per month", "3000", "4000", "USD", "monthly"),
        ("80,000 USD per year", "80000", None, "USD", "yearly"),
        ("EUR 45.000 anual", "45000", None, "EUR", "yearly"),
    ],
)
def test_parse_salary(text, minimum, maximum, currency, period):
    salary = parse_salary(text)
    assert salary is not None
    assert salary.minimum == Decimal(minimum)
    assert salary.maximum == (Decimal(maximum) if maximum else None)
    assert (salary.currency, salary.period) == (currency, period)


@pytest.mark.parametrize(
    "text", ["Sueldo $ 2000", "Requiere 5 años de experiencia", "Llamar al 11 4000 5000"]
)
def test_parse_salary_needs_an_explicit_currency(text):
    assert parse_salary(text) is None


# --- dates -----------------------------------------------------------------------------------


def test_parse_iso_date_is_local_midnight_in_utc():
    assert parse_iso("2026-12-15", BA) == datetime(2026, 12, 15, 3, 0, tzinfo=UTC)
    assert parse_iso("2026-12-15T10:00:00Z", BA) == datetime(2026, 12, 15, 10, 0, tzinfo=UTC)
    assert parse_iso("no es una fecha", BA) is None


def test_at_local_midnight():
    assert at_local_midnight(date(2026, 1, 1), BA) == datetime(2026, 1, 1, 3, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("text", "delta"),
    [
        ("Publicado hace 3 días · 40 postulantes", timedelta(days=3)),
        ("hace una semana", timedelta(weeks=1)),
        ("Posted 2 weeks ago", timedelta(weeks=2)),
        ("30+ days ago", timedelta(days=30)),
        ("hace 5 horas", timedelta(hours=5)),
        ("Publicado ayer", timedelta(days=1)),
        ("posted today", timedelta(0)),
    ],
)
def test_parse_relative(text, delta):
    assert parse_relative(text, NOW) == NOW - delta


def test_parse_relative_ignores_unrelated_words():
    assert parse_relative("Sumate hoy a nuestro equipo", NOW) is None


# --- quality ---------------------------------------------------------------------------------

JOB_TEXT = (
    "Buscamos Analista Funcional. Requisitos: 3 años de experiencia en relevamiento. "
    "Ofrecemos modalidad híbrida. Enviá tu CV."
)


def _candidate(text: str, structured: bool = False) -> PostingCandidate:
    return PostingCandidate(title=text.split(".")[0], description=text, structured=structured)


def test_a_job_posting_passes():
    assert assess(_candidate(JOB_TEXT)) is None


@pytest.mark.parametrize(
    "text",
    [
        "Feliz año nuevo a toda la comunidad.",
        "Webinar gratuito: inscripciones abiertas. Postulate para participar.",
    ],
)
def test_non_job_content_is_flagged(text):
    verdict = assess(_candidate(text))
    assert verdict is not None and verdict.reason == "not_a_job"


def test_closed_posting_is_flagged_even_if_structured():
    verdict = assess(_candidate(f"{JOB_TEXT} No longer accepting applications.", structured=True))
    assert verdict is not None and verdict.reason == "closed"


def test_structured_job_posting_is_trusted():
    assert assess(_candidate("Analista", structured=True)) is None
