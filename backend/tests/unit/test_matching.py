"""Deterministic matching engine: dictionary, extraction, assessment, filters and scoring.

Covers CA-MATCH-1 (same posting + same profile -> same score) and CA-MATCH-2 (an onsite
posting outside the allowed zone is excluded with an explicit reason). Fictitious data only.
"""

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.core.errors import DomainValidationError
from app.modules.matching.assisted import parse_response, redacted_profile, redaction_for
from app.modules.matching.config import ScoringConfig, load_scoring, load_skills
from app.modules.matching.dictionary import Dictionary
from app.modules.matching.engine import MatchingEngine
from app.modules.matching.extract import RuleExtractor, heading_kind, years_of
from app.modules.matching.filters import apply_filters
from tests.matching_data import CVS, TODAY, posting, profile


@pytest.fixture(scope="module")
def engine() -> MatchingEngine:
    return MatchingEngine(load_scoring(), load_skills())


@pytest.fixture(scope="module")
def dictionary() -> Dictionary:
    return Dictionary(load_skills())


def evaluate(engine, prof=None, **overrides):
    return engine.evaluate(posting(**overrides), prof or profile(), CVS, TODAY)


def verdicts(result) -> dict[str, str]:
    return {x.requirement.text: x.assessment.verdict for x in result.requirements}


# --- dictionary ---
def test_aliases_match_whole_words_only(dictionary):
    found = {h.skill for h in dictionary.find_skills("JavaScript, C#, Node.js y Postgres")}
    assert found == {"JavaScript", "C#", "Node.js", "PostgreSQL"}
    assert "Java" not in found
    assert dictionary.find_skills("monday morning standup") == []


def test_role_families_from_titles_and_goals(dictionary):
    assert dictionary.primary_role("Senior Business Analyst") == "business_analysis"
    assert dictionary.primary_role("QA Automation Engineer") == "qa"
    # What follows "más que" is what the person wants to move away from.
    goal = dictionary.goal_families("Producto y análisis funcional más que desarrollo")
    assert "product" in goal and "software_engineering" not in goal


# --- extraction ---
def test_extraction_reads_sections_kinds_years_and_languages(dictionary):
    result = RuleExtractor(dictionary, "B2").extract("Analista", posting().description)
    by_text = {r.text: r for r in result.requirements}
    assert result.sections_found and result.posting_language == "spanish"
    assert by_text["Jira"].kind == "must" and by_text["Power BI"].kind == "nice"
    experience = next(r for r in result.requirements if r.category == "experience")
    assert experience.years == 3 and experience.area == "business_analysis"
    language = next(r for r in result.requirements if r.category == "language")
    assert (language.language, language.level) == ("english", "B1")
    # Benefits are not requirements.
    assert not any("Prepaga" in r.quote for r in result.requirements)


def test_bullets_that_start_like_headings_are_requirements():
    assert heading_kind("Requisitos:") == "must"
    assert heading_kind("Experiencia") == "must"
    assert heading_kind("Experiencia con Jira y SQL", mentions_skills=True) is None
    assert heading_kind("Nice-to-Have:") == "nice"


def test_english_posting_without_level_gets_implicit_english_requirement(dictionary):
    text = (
        "About the role\nWe are looking for a developer to join our team and you will work "
        "with the product team.\n\nRequirements:\n- 2+ years of experience with Python\n"
        "- Strong SQL skills\n- You are curious and your code is clean\n"
    )
    result = RuleExtractor(dictionary, "B2").extract("Backend Developer", text)
    implicit = [r for r in result.requirements if r.implicit]
    assert result.posting_language == "english"
    assert len(implicit) == 1 and implicit[0].level == "B2"


def test_years_of():
    assert years_of("Al menos 5 años de experiencia") == 5
    assert years_of("3+ years in product") == 3
    assert years_of("Experiencia en SQL") is None


# --- assessment ---
def test_assessment_verdicts_and_evidence(engine):
    result = evaluate(
        engine,
        description=(
            "Requisitos:\n- Python\n- Django\n- Flask\n- Kubernetes\n- Comunicación efectiva\n"
            "- Inglés avanzado\n- 2 años de experiencia en testing\n"
        ),
    )
    by_text = {x.requirement.text: x.assessment for x in result.requirements}
    assert by_text["Python"].verdict == "met" and by_text["Python"].evidence == ("beta-dev",)
    assert by_text["Flask"].verdict == "partial"  # another backend framework (Django)
    assert by_text["Kubernetes"].verdict == "unmet"
    assert by_text["Communication"].verdict == "unknown"  # soft skills are never "unmet"
    assert by_text["Inglés C1"].verdict == "unmet"  # B1 vs C1: two levels short
    testing = next(a for t, a in by_text.items() if "testing" in t.lower() and "años" in t)
    # Only a course backs testing: training is not work experience.
    assert testing.verdict == "unmet" and "Formación" in testing.note


# --- filters (CA-MATCH-2) ---
def test_onsite_outside_allowed_zone_is_excluded_with_reason(engine):
    result = evaluate(engine, work_mode="onsite", location="Rosario, Santa Fe")
    assert result.status == "excluded" and result.priority == "excluded"
    assert result.score is None
    assert result.exclusions[0].reason == "filter_work_mode"
    assert "presencial" in result.exclusions[0].detail


def test_hybrid_outside_zone_excluded_unless_relocation(engine):
    outside = {"work_mode": "hybrid", "location": "Santiago, Chile"}
    excluded = evaluate(engine, **outside)
    assert excluded.exclusions[0].reason == "filter_location"
    relocating = evaluate(engine, profile(relocation=True), **outside)
    assert relocating.status == "completed"
    assert "relocation_required" in {a.key for a in relocating.adjustments}


def test_unknown_location_or_mode_never_excludes(engine):
    assert evaluate(engine, work_mode="unknown", location=None).status == "completed"


def test_salary_floor_per_currency_without_exchange_rates():
    prefs = profile().preferences
    low_ars = posting(salary_max=Decimal(900000), salary_currency="ARS", salary_period="monthly")
    assert apply_filters(low_ars, prefs).exclusions[0].reason == "filter_salary"
    # 24,000 USD a year = 2,000 a month, above the 1,500 USD alternative minimum.
    usd = posting(salary_max=Decimal(24000), salary_currency="USD", salary_period="yearly")
    assert apply_filters(usd, prefs).exclusions == []
    # Unknown period or an implausible amount (an hourly rate, "120" meaning 120k): no exclusion.
    no_period = posting(salary_max=Decimal(900000), salary_currency="ARS", salary_period=None)
    assert apply_filters(no_period, prefs).exclusions == []
    hourly = posting(salary_max=Decimal(50), salary_currency="USD", salary_period="monthly")
    assert apply_filters(hourly, prefs).exclusions == []
    # A currency without a floor is never excluded.
    eur = posting(salary_max=Decimal(10), salary_currency="EUR", salary_period="monthly")
    assert apply_filters(eur, prefs).exclusions == []


def test_excluded_companies_and_keywords():
    prefs = profile(
        excluded_companies=["Empresa Ejemplo"], excluded_keywords=["comisión"]
    ).preferences
    reasons = {e.reason for e in apply_filters(posting(), prefs).exclusions}
    assert "filter_excluded_company" in reasons


# --- scoring (CA-MATCH-1) ---
def test_same_posting_and_profile_give_the_same_result(engine):
    first = evaluate(engine)
    second = MatchingEngine(load_scoring(), load_skills()).evaluate(
        posting(), profile(), CVS, TODAY
    )
    assert first.score == second.score and first.rationale == second.rationale
    assert verdicts(first) == verdicts(second)


def test_score_breakdown_adjustments_and_recommendation(engine):
    result = evaluate(engine)
    keys = {a.key for a in result.adjustments}
    assert {"role_match", "north_star_alignment"} <= keys
    assert result.score == min(100.0, result.base_score + sum(a.points for a in result.adjustments))
    assert result.priority == "high" and result.recommendation == "apply"
    assert result.recommended_cv == "ba-es"  # role and language match
    assert "Power BI" in result.gaps


def test_roles_the_goal_moves_away_from_are_penalized(engine):
    dev = evaluate(engine, title="Desarrolladora Python Semi Senior")
    keys = {a.key for a in dev.adjustments}
    assert "north_star_misalignment" in keys and "north_star_alignment" not in keys


def test_no_evaluable_requirements_gives_no_score(engine):
    result = evaluate(engine, description="Sumate a nuestro equipo. Beneficios: prepaga.")
    assert result.score is None and result.priority == "low" and result.confidence == "low"


def test_red_flags_penalize(engine):
    base = evaluate(engine)
    flagged = evaluate(engine, description=posting().description + "\nTrabajo 100% a comisión.")
    assert any(a.key.startswith("red_flag:") for a in flagged.adjustments)
    assert flagged.base_score == base.base_score


def test_scoring_config_rejects_inconsistent_thresholds():
    data = load_scoring().model_dump()
    data["priority_thresholds"] = {"high": 40, "medium": 60}
    with pytest.raises(ValidationError):
        ScoringConfig.model_validate(data)


# --- assisted provider: parsing and redaction ---
def test_parse_response_accepts_fenced_json_and_rejects_extra_fields():
    body = '{"package_version": "assisted-1", "profile_version": 1, "evaluations": [%s]}'
    item = '{"posting_id": "00000000-0000-0000-0000-000000000001", "requirements": []}'
    parsed = parse_response("Acá va:\n```json\n" + body % item + "\n```")
    assert parsed.profile_version == 1
    with pytest.raises(DomainValidationError):
        parse_response(body % item.replace("}", ', "score": 99}'))
    with pytest.raises(DomainValidationError):
        parse_response("no json here")


def test_redacted_profile_has_no_personal_data():
    doc = profile()
    red = redaction_for(doc)
    text = str(redacted_profile(doc, red))
    for secret in (
        "Lucía Prueba",
        "lucia@example.com",
        "ACME Ficticia",
        "Beta Inventada",
        "1000000",
    ):
        assert secret not in text
    assert red.alias_to_key == {
        "exp-1": "acme-ba",
        "exp-2": "beta-dev",
        "edu-1": "lic-sistemas",
        "cert-1": "cert-qa",
    }
