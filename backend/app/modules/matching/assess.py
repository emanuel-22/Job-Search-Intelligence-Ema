"""Requirement assessment against a profile version (docs/SCORING.md §3).

`ProfileFacts` is a read-only digest of a `ProfileDocument`: canonical skills with the profile
items that back them, experience periods, languages and education. Every verdict cites
existing profile keys as evidence; nothing outside the profile counts ("nunca inventar").

Verdicts:
- `met` (evidence), `partial` (adjacent evidence), `unmet` (the profile does not cover it),
- `unknown` (cannot be judged: e.g. a soft skill a CV rarely proves, or an unclassified line).
"""

import re
from dataclasses import dataclass, field
from datetime import date
from typing import Literal

from app.modules.discovery.normalize import fold
from app.modules.matching.dictionary import Dictionary
from app.modules.matching.extract import LANGUAGES, Requirement, level_of
from app.modules.profile.schemas import ProfileDocument

Verdict = Literal["met", "partial", "unmet", "unknown"]
CEFR_ORDER = ["A1", "A2", "B1", "B2", "C1", "C2"]
# Skill families that show work in a role family without holding its title.
ROLE_SKILL_FAMILIES = {
    "business_analysis": {"analysis", "modeling"},
    "product": {"product"},
    "agile": {"agile"},
    "project_management": {"project_management"},
    "qa": {"testing", "testing_tool"},
    "ai_engineering": {"ai"},
    "software_engineering": {"programming_language", "backend_framework", "frontend"},
}
# Soft skills are rarely proven by a CV: missing evidence means "unknown", never "unmet".
UNPROVABLE_FAMILIES = frozenset({"soft"})
_RELATED_FIELD = re.compile(
    r"\b(sistemas|informatica|computacion|computer|software|ingenieria|engineering|"
    r"information|tecnologia|technology|analisis)\b"
)


@dataclass(frozen=True)
class Assessment:
    verdict: Verdict
    evidence: tuple[str, ...] = ()
    note: str = ""


@dataclass(frozen=True)
class Period:
    key: str
    label: str
    start: date
    end: date
    text: str  # folded role + description + skills


@dataclass
class ProfileFacts:
    skills: dict[str, set[str]] = field(default_factory=dict)  # canonical -> evidence keys
    families: dict[str, set[str]] = field(default_factory=dict)  # family -> canonical skills
    periods: list[Period] = field(default_factory=list)
    languages: dict[str, str | None] = field(default_factory=dict)  # language -> CEFR/None
    education: list[tuple[str, str, str]] = field(default_factory=list)  # key, text, status
    labels: dict[str, str] = field(default_factory=dict)  # profile key -> readable label

    @classmethod
    def build(cls, doc: ProfileDocument, dictionary: Dictionary, today: date) -> "ProfileFacts":
        facts = cls()

        def add(name_or_text: str, evidence: list[str] | tuple[str, ...]) -> None:
            for hit in dictionary.find_skills(name_or_text):
                facts.skills.setdefault(hit.skill, set()).update(evidence)

        for skill in doc.skills:
            add(skill.name, skill.evidence)
        for exp in doc.experience:
            facts.labels[exp.key] = f"{exp.role} ({exp.start[:4]}–{(exp.end or 'actual')[:7]})"
            for name in exp.skills:
                add(name, [exp.key])
            add(f"{exp.role}. {exp.description or ''} {' '.join(exp.achievements)}", [exp.key])
            facts.periods.append(
                Period(
                    key=exp.key,
                    label=exp.role,
                    start=_month(exp.start),
                    end=today if exp.is_current or not exp.end else _month(exp.end, end=True),
                    text=fold(f"{exp.role} {exp.description or ''} {' '.join(exp.skills)}"),
                )
            )
        for edu in doc.education:
            facts.labels[edu.key] = edu.degree
            text = fold(f"{edu.degree} {edu.field or ''}")
            facts.education.append((edu.key, text, edu.status))
            add(f"{edu.degree} {edu.field or ''} {edu.notes or ''}", [edu.key])
        for cert in doc.certifications:
            facts.labels[cert.key] = cert.name
            add(f"{cert.name} {cert.category or ''}", [cert.key])
        for lang in doc.languages:
            folded = fold(lang.name)
            code = next(
                (
                    c
                    for c, pats in LANGUAGES.items()
                    if any(re.search(rf"\b{p}\b", folded) for p in pats)
                ),
                "spanish" if re.search(r"\b(espanol|spanish|castellano)\b", folded) else folded,
            )
            level = lang.level if lang.level not in ("unknown", "native") else None
            if lang.level == "native":
                level = "C2"
            if level is None and lang.notes:  # e.g. "Intermedio (autodeclarado)"
                level = level_of(fold(lang.notes))
            facts.languages[code] = level
        for name in facts.skills:
            facts.families.setdefault(dictionary.family_of[name], set()).add(name)
        return facts


def _month(value: str, end: bool = False) -> date:
    year, _, month = value.partition("-")
    m = int(month) if month else (12 if end else 1)
    if end:  # inclusive end of month
        return date(int(year) + (m == 12), m % 12 + 1, 1)
    return date(int(year), m, 1)


def years_in(periods: list[Period]) -> float:
    """Total years covered by possibly overlapping periods (overlaps counted once)."""
    spans = sorted((p.start, p.end) for p in periods)
    total = 0
    current_start, current_end = None, None
    for start, end in spans:
        if current_end is None or start > current_end:
            if current_end is not None:
                total += (current_end - current_start).days
            current_start, current_end = start, end
        else:
            current_end = max(current_end, end)
    if current_end is not None:
        total += (current_end - current_start).days
    return round(total / 365.25, 1)


class Assessor:
    def __init__(self, dictionary: Dictionary, partial_ratio: float = 0.6) -> None:
        self.dictionary = dictionary
        self.partial_ratio = partial_ratio

    def assess(self, req: Requirement, facts: ProfileFacts) -> Assessment:
        if req.category == "skill" and req.skill:
            return self._skill(req.skill, facts)
        if req.category == "experience" and req.years:
            return self._experience(req, facts)
        if req.category == "language" and req.language and req.level:
            return self._language(req.language, req.level, facts)
        if req.category == "education":
            return self._education(facts)
        return Assessment("unknown", note="No se puede evaluar automáticamente.")

    def _skill(self, skill: str, facts: ProfileFacts) -> Assessment:
        if skill in facts.skills:
            return Assessment("met", tuple(sorted(facts.skills[skill])))
        family = self.dictionary.family_of.get(skill)
        if family in UNPROVABLE_FAMILIES:
            return Assessment(
                "unknown", note="Habilidad blanda: el perfil no la prueba ni la descarta."
            )
        related = sorted(facts.families.get(family, set()) - {skill}) if family else []
        if related and family != "domain":
            evidence = sorted({k for name in related for k in facts.skills[name]})
            return Assessment(
                "partial", tuple(evidence), f"Experiencia relacionada: {', '.join(related)}."
            )
        return Assessment("unmet")

    def _experience(self, req: Requirement, facts: ProfileFacts) -> Assessment:
        periods = facts.periods
        if req.area in self.dictionary.config.roles:
            return self._role_experience(req, facts)
        if req.area:  # a skill: periods whose text mentions it, or backed by it
            evidence = facts.skills.get(req.area, set())
            aliases = [fold(a) for a in self.dictionary.config.skills[req.area].aliases]
            periods = [p for p in periods if p.key in evidence or any(a in p.text for a in aliases)]
        if not periods:
            return Assessment("unmet", note="Sin experiencia registrada en esa área.")
        have = years_in(periods)
        keys = tuple(p.key for p in periods)
        note = f"{have:g} años registrados."
        if have >= req.years:
            return Assessment("met", keys, note)
        if have >= req.years * self.partial_ratio:
            return Assessment("partial", keys, note)
        return Assessment("unmet", keys, note)

    def _role_experience(self, req: Requirement, facts: ProfileFacts) -> Assessment:
        """Years in a role family: positions with that title count fully; positions whose
        skills belong to the family (e.g. testing done as a developer) can reach "partial"."""
        assert req.years and req.area
        titled = [p for p in facts.periods if req.area in self.dictionary.role_families(p.label)]
        families = ROLE_SKILL_FAMILIES.get(req.area, set())
        backing = {
            k for f in families for name in facts.families.get(f, set()) for k in facts.skills[name]
        }
        related = [p for p in facts.periods if p.key in backing and p not in titled]
        have = years_in(titled)
        if titled and have >= req.years:
            return Assessment(
                "met", tuple(p.key for p in titled), f"{have:g} años en puestos de ese rol."
            )
        broad = years_in(titled + related)
        keys = tuple(p.key for p in titled + related)
        if keys and broad >= req.years * self.partial_ratio:
            return Assessment(
                "partial", keys, f"{have:g} años con ese título; {broad:g} con tareas de ese tipo."
            )
        if keys:
            return Assessment("unmet", keys, f"{broad:g} años con tareas de ese tipo.")
        if backing:  # courses/certifications only: training is not work experience
            return Assessment(
                "unmet",
                tuple(sorted(backing)),
                "Formación en el área, sin experiencia laboral registrada.",
            )
        return Assessment("unmet", note="Sin experiencia registrada en esa área.")

    def _language(self, language: str, level: str, facts: ProfileFacts) -> Assessment:
        if language not in facts.languages:
            return Assessment("unmet", note="El idioma no figura en el perfil.")
        have = facts.languages[language]
        if have is None:
            return Assessment("unknown", note="El perfil no indica el nivel.")
        gap = CEFR_ORDER.index(level) - CEFR_ORDER.index(have)
        note = f"Nivel del perfil: {have}."
        if gap <= 0:
            return Assessment("met", note=note)
        if gap == 1:
            return Assessment("partial", note=note)
        return Assessment("unmet", note=note)

    def _education(self, facts: ProfileFacts) -> Assessment:
        related = [(k, s) for k, text, s in facts.education if _RELATED_FIELD.search(text)]
        completed = [k for k, s in related if s == "completed"]
        if completed:
            return Assessment("met", tuple(completed))
        if related:
            return Assessment("partial", tuple(k for k, _ in related), "Formación en curso.")
        if facts.education:
            return Assessment(
                "partial", tuple(k for k, _, _ in facts.education), "Formación en otra área."
            )
        return Assessment("unmet")
