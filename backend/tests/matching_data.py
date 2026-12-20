"""Fictitious profile and postings for the matching tests. Never put real personal data here."""

from datetime import date

from app.modules.matching.engine import CVInfo
from app.modules.matching.filters import PostingFacts
from app.modules.profile.schemas import ProfileDocument

TODAY = date(2026, 12, 20)


def profile_dict(**preferences) -> dict:
    prefs = {
        "target_roles": ["Business Analyst", "Product Owner"],
        "seniority": ["semi-senior", "senior"],
        "work_modes": ["remote", "hybrid"],
        "allowed_locations": ["Córdoba"],
        "relocation": False,
        "min_salary": 1000000,
        "salary_currency": "ARS",
        "salary_period": "monthly",
        "alternative_min_salaries": [{"amount": 1500, "currency": "USD", "period": "monthly"}],
        "north_star": "Roles de análisis funcional y producto más que desarrollo puro",
    }
    prefs.update(preferences)
    return {
        "basics": {"full_name": "Lucía Prueba", "email": "lucia@example.com"},
        "experience": [
            {
                "key": "acme-ba",
                "company": "ACME Ficticia SRL",
                "role": "Analista Funcional",
                "start": "2021-01",
                "is_current": True,
                "description": (
                    "Relevamiento de requerimientos e historias de usuario en ACME Ficticia SRL."
                ),
                "skills": ["Jira", "SQL", "Scrum", "BPMN"],
            },
            {
                "key": "beta-dev",
                "company": "Beta Inventada SA",
                "role": "Desarrolladora Python",
                "start": "2018-03",
                "end": "2020-12",
                "skills": ["Python", "Django", "PostgreSQL"],
            },
        ],
        "education": [
            {
                "key": "lic-sistemas",
                "institution": "Universidad Imaginaria",
                "degree": "Licenciatura en Sistemas",
                "status": "completed",
            }
        ],
        "certifications": [
            {"key": "cert-qa", "name": "Testing de software", "issuer": "Academia Demo"}
        ],
        "languages": [
            {"name": "Español", "level": "native"},
            {"name": "Inglés", "level": "B1"},
        ],
        "skills": [
            {"name": "Postman", "category": "tool", "evidence": ["cert-qa"]},
            {"name": "Comunicación", "category": "soft"},
        ],
        "preferences": prefs,
    }


def profile(**preferences) -> ProfileDocument:
    return ProfileDocument.model_validate(profile_dict(**preferences))


CVS = [
    CVInfo("ba-es", "CV Analista", "es", ("business-analysis", "product")),
    CVInfo("dev-en", "CV Developer", "en", ("software-engineering", "python")),
]

BA_DESCRIPTION = """Sobre el rol
Buscamos una Analista Funcional para nuestro equipo de producto.

Requisitos:
- 3+ años de experiencia como analista funcional
- Experiencia con Jira y SQL
- Conocimiento de Scrum
- Inglés intermedio

Deseable:
- Experiencia con Power BI
- Conocimientos de BPMN

Beneficios:
- Prepaga y home office
"""


def posting(**overrides) -> PostingFacts:
    values = {
        "title": "Analista Funcional Semi Senior",
        "company": "Empresa Ejemplo",
        "location": "Argentina",
        "work_mode": "remote",
        "description": BA_DESCRIPTION,
        "seniority": "semi-senior",
    }
    values.update(overrides)
    return PostingFacts(**values)
