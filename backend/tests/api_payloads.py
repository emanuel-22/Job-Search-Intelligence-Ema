"""Recorded-style responses of the public job APIs, with fictitious content only.

The shapes mirror the real responses verified on 2026-12-19 (docs/SOURCES_POLICY.md §3);
companies, people and texts are invented. `fake_fetcher()` routes requests to these payloads
through `httpx2.MockTransport`, so no test ever touches the network.
"""

from collections.abc import Callable
from typing import Any

import httpx2

from app.modules.discovery.http import HttpFetcher

JOB_TEXT = (
    "<p>Buscamos una persona para relevar requerimientos y documentar casos de uso.</p>"
    "<ul><li>3 años de experiencia como analista funcional</li><li>Inglés intermedio</li></ul>"
    "<p>Modalidad remota. Postulate desde el formulario.</p>"
)


def greenhouse_job(job_id: int = 4001, published: str = "2026-12-18T10:00:00-05:00", **extra):
    return {
        "id": job_id,
        "internal_job_id": job_id + 1,
        "title": "Analista Funcional",
        "updated_at": "2026-12-18T11:00:00-05:00",
        "first_published": published,
        "requisition_id": "R-1",
        "absolute_url": f"https://boards.greenhouse.io/empresaficticia/jobs/{job_id}",
        "company_name": "Empresa Ficticia",
        "location": {"name": "Buenos Aires, Argentina"},
        "language": "es",
        "metadata": [
            {"id": 1, "name": "Work Model", "value": "Hybrid", "value_type": "single_select"}
        ],
        # The list endpoint returns the HTML entity-escaped.
        "content": JOB_TEXT.replace("<", "&lt;").replace(">", "&gt;"),
        **extra,
    }


def lever_job(job_id: str = "0a1b2c3d-0000-4000-8000-000000000001", created_ms: int = 0, **extra):
    return {
        "id": job_id,
        "text": "Product Owner",
        "categories": {
            "commitment": "Full-time",
            "department": "Producto",
            "location": "Remote - LATAM",
            "team": "Plataforma",
            "allLocations": ["Remote - LATAM"],
        },
        "createdAt": created_ms or 1_797_588_000_000,  # 2026-12-18T10:00:00Z (ms)
        "descriptionPlain": "Buscamos Product Owner para el equipo de plataforma.",
        "description": "<p>Buscamos Product Owner para el equipo de plataforma.</p>",
        "lists": [
            {"text": "Requisitos", "content": "<li>Experiencia con Scrum</li><li>Backlog</li>"}
        ],
        "additionalPlain": "Trabajo remoto desde LATAM.",
        "workplaceType": "remote",
        "country": "AR",
        "hostedUrl": f"https://jobs.lever.co/ficticia/{job_id}",
        "applyUrl": f"https://jobs.lever.co/ficticia/{job_id}/apply",
        "salaryRange": {
            "currency": "USD",
            "interval": "per-month-salary",
            "min": 2000,
            "max": 3000,
        },
        **extra,
    }


def ashby_job(job_id: str = "aaaaaaaa-0000-4000-8000-000000000002", **extra):
    return {
        "id": job_id,
        "title": "Scrum Master",
        "department": "Ingeniería",
        "team": "Agilidad",
        "employmentType": "FullTime",
        "location": "Buenos Aires",
        "secondaryLocations": [{"location": "Montevideo"}],
        "publishedAt": "2026-12-18T12:00:00.000+00:00",
        "isListed": True,
        "isRemote": False,
        "workplaceType": "Hybrid",
        "jobUrl": f"https://jobs.ashbyhq.com/ficticia/{job_id}",
        "applyUrl": f"https://jobs.ashbyhq.com/ficticia/{job_id}/application",
        "descriptionHtml": JOB_TEXT,
        "descriptionPlain": "Buscamos Scrum Master. Requisitos: 3 años facilitando equipos.",
        "compensation": {
            "summaryComponents": [
                {
                    "compensationType": "Salary",
                    "interval": "1 YEAR",
                    "currencyCode": "USD",
                    "minValue": 30000,
                    "maxValue": 40000,
                }
            ]
        },
        **extra,
    }


def getonbrd_job(slug: str = "analista-funcional-empresa-ficticia", published: int = 0, **extra):
    attributes = {
        "title": "Analista Funcional",
        "description_headline": "Sobre el rol",
        "description": JOB_TEXT,
        "functions_headline": "Funciones",
        "functions": "<p>Relevar y documentar requerimientos.</p>",
        "desirable_headline": "Deseable",
        "desirable": "<p>Conocimientos de BPMN.</p>",
        "benefits_headline": "Beneficios",
        "benefits": "<p>Horario flexible.</p>",
        "projects": None,
        "remote": True,
        "remote_modality": "fully_remote",
        "remote_zone": None,
        "countries": ["Argentina"],
        "min_salary": 1800,
        "max_salary": 2500,
        "published_at": published or 1_797_588_000,  # 2026-12-18T10:00:00Z
        "modality": {"data": {"id": 1, "type": "modality"}},
        "seniority": {"data": {"id": 3, "type": "seniority"}},
        "company": {"data": {"id": "ficticia", "attributes": {"name": "Empresa Ficticia"}}},
    }
    attributes |= extra
    return {
        "id": slug,
        "type": "job",
        "attributes": attributes,
        "links": {"public_url": f"https://www.getonbrd.com/jobs/programming/{slug}"},
    }


def himalayas_job(guid: str = "https://himalayas.app/companies/ficticia/jobs/po-1", **extra):
    return {
        "title": "Product Owner",
        "excerpt": "Product Owner remoto para LATAM.",
        "companyName": "Empresa Ficticia",
        "employmentType": "Full Time",
        "minSalary": 30000,
        "maxSalary": 45000,
        "salaryPeriod": "annual",
        "seniority": ["Mid-level"],
        "currency": "USD",
        "locationRestrictions": ["Argentina"],
        "description": JOB_TEXT,
        "pubDate": 1_797_588_000,
        "applicationLink": guid,
        "guid": guid,
        **extra,
    }


def remotive_job(job_id: int = 9001, published: str = "2026-12-18T10:00:00", **extra):
    return {
        "id": job_id,
        "url": f"https://remotive.com/remote-jobs/project-management/project-manager-{job_id}",
        "title": "Project Manager",
        "company_name": "Empresa Ficticia",
        "category": "Project Management",
        "tags": ["agile"],
        "job_type": "full_time",
        "publication_date": published,
        "candidate_required_location": "LATAM",
        "salary": "USD 2500 - 3500 / month",
        "description": JOB_TEXT,
        **extra,
    }


Handler = Callable[[httpx2.Request], httpx2.Response]


def route(routes: dict[str, Any]) -> Handler:
    """Map a URL path prefix to a JSON body, an int status or a callable(request) -> Response."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        for prefix, answer in routes.items():
            if f"{request.url.host}{request.url.path}".startswith(prefix):
                if callable(answer):
                    return answer(request)
                if isinstance(answer, int):
                    return httpx2.Response(answer)
                return httpx2.Response(200, json=answer)
        return httpx2.Response(404)

    return handler


def fake_fetcher(handler: Handler) -> HttpFetcher:
    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    return HttpFetcher(client=client, delay_seconds=0, backoff_seconds=0, sleep=lambda _s: None)
