"""Matching engine: filters -> extraction -> assessment -> deterministic score (ADR-0003).

`evaluate()` is a pure function of (posting, profile version, base CVs, configuration, today):
the same inputs always give the same result (CA-MATCH-1). The extractor only classifies; the
number is computed here, with the weights of `config/scoring.yaml`.
"""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal

from app.modules.discovery.normalize import fold
from app.modules.matching.assess import Assessment, Assessor, ProfileFacts
from app.modules.matching.config import ScoringConfig, SkillsConfig
from app.modules.matching.dictionary import Dictionary
from app.modules.matching.extract import Extraction, Requirement, RuleExtractor
from app.modules.matching.filters import Exclusion, PostingFacts, apply_filters, money
from app.modules.profile.schemas import ProfileDocument

RULES_VERSION = "rules-1"  # bump when extraction/assessment code changes
Priority = Literal["high", "medium", "low", "excluded"]
Recommendation = Literal["apply", "consider", "skip"]
Confidence = Literal["high", "medium", "low"]

SENIORITY_RANK = {"intern": 0, "junior": 1, "semi-senior": 2, "senior": 3, "lead": 4, "expert": 4}
# Skill families -> CV focus tags, to pick the base CV.
FAMILY_TAGS = {
    "ai": ["ai"],
    "testing": ["qa", "testing"],
    "testing_tool": ["qa", "testing"],
    "agile": ["agile"],
    "product": ["product"],
    "project_management": ["project-management"],
    "analysis": ["business-analysis"],
    "programming_language": ["software-engineering", "programming"],
    "backend_framework": ["software-engineering", "backend"],
    "frontend": ["software-engineering", "full-stack"],
}


@dataclass(frozen=True)
class CVInfo:
    key: str
    label: str
    language: str
    focus_tags: tuple[str, ...]


@dataclass(frozen=True)
class Adjustment:
    key: str
    label: str
    points: float


@dataclass(frozen=True)
class AssessedRequirement:
    requirement: Requirement
    assessment: Assessment


@dataclass
class EvaluationResult:
    status: Literal["completed", "excluded"]
    score: float | None
    priority: Priority
    recommendation: Recommendation
    confidence: Confidence
    exclusions: list[Exclusion] = field(default_factory=list)
    requirements: list[AssessedRequirement] = field(default_factory=list)
    adjustments: list[Adjustment] = field(default_factory=list)
    base_score: float | None = None
    recommended_cv: str | None = None
    cv_reason: str | None = None
    transferable: list[str] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    rationale: str = ""
    role_family: str | None = None
    sections_found: bool = False
    posting_language: str = "unknown"


class MatchingEngine:
    def __init__(self, scoring: ScoringConfig, skills: SkillsConfig) -> None:
        self.cfg = scoring
        self.dictionary = Dictionary(skills)
        self.extractor = RuleExtractor(self.dictionary, scoring.implicit_english_level)
        self.assessor = Assessor(self.dictionary, scoring.experience_partial_ratio)

    def facts(self, profile: ProfileDocument, today: date) -> ProfileFacts:
        return ProfileFacts.build(profile, self.dictionary, today)

    def evaluate(
        self,
        posting: PostingFacts,
        profile: ProfileDocument,
        cvs: list[CVInfo],
        today: date,
        extraction: Extraction | None = None,
        assessments: list[Assessment] | None = None,
        facts: ProfileFacts | None = None,
    ) -> EvaluationResult:
        """Evaluate one posting. `extraction`/`assessments` come from another extractor
        (e.g. the assisted provider); by default the rule engine produces them."""
        prefs = profile.preferences
        filtered = apply_filters(posting, prefs)
        role = self.dictionary.primary_role(posting.title)
        if filtered.exclusions:
            details = " ".join(e.detail for e in filtered.exclusions)
            return EvaluationResult(
                status="excluded",
                score=None,
                priority="excluded",
                recommendation="skip",
                confidence="high",
                exclusions=filtered.exclusions,
                rationale=f"Excluida por tus preferencias. {details}",
                role_family=role,
            )

        facts = facts or self.facts(profile, today)
        extraction = extraction or self.extractor.extract(posting.title, posting.description)
        if assessments is None:
            assessments = [self.assessor.assess(r, facts) for r in extraction.requirements]
        assessed = [
            AssessedRequirement(r, a)
            for r, a in zip(extraction.requirements, assessments, strict=True)
        ]

        base = self._base_score(assessed)
        adjustments = self._adjustments(posting, profile, role, assessed, filtered)
        score = None
        if base is not None:
            score = round(max(0.0, min(100.0, base + sum(a.points for a in adjustments))), 1)

        unmet_must = [
            x for x in assessed if x.assessment.verdict == "unmet" and x.requirement.kind == "must"
        ]
        priority = self._priority(score)
        recommendation = self._recommendation(score, len(unmet_must))
        confidence = self._confidence(assessed, extraction.sections_found)
        cv_key, cv_reason = self._recommend_cv(cvs, role, assessed, extraction.posting_language)
        result = EvaluationResult(
            status="completed",
            score=score,
            priority=priority,
            recommendation=recommendation,
            confidence=confidence,
            requirements=assessed,
            adjustments=adjustments,
            base_score=base,
            recommended_cv=cv_key,
            cv_reason=cv_reason,
            transferable=[
                x.requirement.text for x in assessed if x.assessment.verdict == "partial"
            ],
            gaps=[
                x.requirement.text
                for x in sorted(assessed, key=lambda x: x.requirement.kind != "must")
                if x.assessment.verdict == "unmet"
            ],
            role_family=role,
            sections_found=extraction.sections_found,
            posting_language=extraction.posting_language,
        )
        result.rationale = self._rationale(result, cvs)
        return result

    # --- scoring ---
    def _base_score(self, assessed: list[AssessedRequirement]) -> float | None:
        numerator = denominator = 0.0
        for x in assessed:
            value = self.cfg.verdicts.get(x.assessment.verdict)  # type: ignore[call-overload]
            if value is None or x.requirement.category == "other":
                continue
            weight = (
                self.cfg.weights.kind[x.requirement.kind]
                * self.cfg.weights.category[x.requirement.category]
            )
            numerator += weight * value
            denominator += weight
        return round(100 * numerator / denominator, 1) if denominator else None

    def _adjustments(
        self,
        posting: PostingFacts,
        profile: ProfileDocument,
        role: str | None,
        assessed: list[AssessedRequirement],
        filtered,
    ) -> list[Adjustment]:
        cfg, prefs, out = self.cfg.adjustments, profile.preferences, []
        target_families = {f for t in prefs.target_roles for f in self.dictionary.role_families(t)}
        if role and role in target_families and cfg.role_match:
            out.append(
                Adjustment(
                    "role_match", f"Rol objetivo ({self.dictionary.label(role)})", cfg.role_match
                )
            )
        if (
            role
            and role in self.dictionary.goal_families(prefs.north_star)
            and cfg.north_star_alignment
        ):
            out.append(
                Adjustment(
                    "north_star_alignment",
                    "Alineada con tu objetivo profesional",
                    cfg.north_star_alignment,
                )
            )
        elif (
            role
            and role in self.dictionary.goal_avoided_families(prefs.north_star)
            and cfg.north_star_misalignment
        ):
            out.append(
                Adjustment(
                    "north_star_misalignment",
                    "Se aleja de tu objetivo profesional",
                    cfg.north_star_misalignment,
                )
            )

        ranks = [SENIORITY_RANK[s] for s in prefs.seniority if s in SENIORITY_RANK]
        level = SENIORITY_RANK.get(posting.seniority or "")
        if ranks and level is not None:
            if level < min(ranks) and cfg.seniority_below:
                out.append(
                    Adjustment(
                        "seniority_below",
                        f"Seniority {posting.seniority}, por debajo de lo que buscás",
                        cfg.seniority_below,
                    )
                )
            elif level > max(ranks) and cfg.seniority_above:
                out.append(
                    Adjustment(
                        "seniority_above",
                        f"Seniority {posting.seniority}, por encima de tu rango",
                        cfg.seniority_above,
                    )
                )

        if filtered.relocation and cfg.relocation_required:
            out.append(
                Adjustment(
                    "relocation_required",
                    f"Requiere mudanza: {filtered.relocation}",
                    cfg.relocation_required,
                )
            )
        if (
            prefs.target_salary
            and filtered.salary_monthly is not None
            and posting.salary_currency == prefs.salary_currency
            and cfg.salary_below_target
        ):
            target = (
                prefs.target_salary / 12 if prefs.salary_period == "yearly" else prefs.target_salary
            )
            if filtered.salary_monthly < target:
                out.append(
                    Adjustment(
                        "salary_below_target",
                        "Salario publicado debajo de tu objetivo "
                        f"({money(target, posting.salary_currency)})",
                        cfg.salary_below_target,
                    )
                )

        text = fold(f"{posting.title}\n{posting.description}")
        max_years = max((x.requirement.years or 0 for x in assessed), default=0)
        for flag in self.cfg.red_flags:
            hit = any(fold(p) in text for p in flag.patterns)
            if flag.min_years_for_junior is not None:
                hit = (
                    posting.seniority in ("intern", "junior")
                    and max_years >= flag.min_years_for_junior
                )
            if hit:
                out.append(
                    Adjustment(
                        f"red_flag:{flag.key}", f"Señal de alerta: {flag.label}", flag.penalty
                    )
                )
        return out

    def _priority(self, score: float | None) -> Priority:
        if score is None:
            return "low"
        if score >= self.cfg.priority_thresholds.high:
            return "high"
        if score >= self.cfg.priority_thresholds.medium:
            return "medium"
        return "low"

    def _recommendation(self, score: float | None, unmet_must: int) -> Recommendation:
        rules = self.cfg.recommendation
        if score is None:
            return "consider"
        if score >= rules.apply.min_score and unmet_must <= rules.apply.max_unmet_must:
            return "apply"
        if score >= rules.consider.min_score:
            return "consider"
        return "skip"

    def _confidence(self, assessed: list[AssessedRequirement], sections_found: bool) -> Confidence:
        if not assessed:
            return "low"
        known = sum(
            x.assessment.verdict != "unknown" and x.requirement.category != "other"
            for x in assessed
        )
        ratio = known / len(assessed)
        if ratio >= self.cfg.coverage.high_known_ratio and sections_found and known >= 5:
            return "high"
        if ratio >= self.cfg.coverage.min_known_ratio and known >= 3:
            return "medium"
        return "low"

    def _recommend_cv(
        self,
        cvs: list[CVInfo],
        role: str | None,
        assessed: list[AssessedRequirement],
        language: str,
    ) -> tuple[str | None, str | None]:
        if not cvs:
            return None, None
        role_tags = set(self.dictionary.config.roles[role].cv_tags) if role else set()
        skill_tags: set[str] = set()
        for x in assessed:
            if x.requirement.skill:
                family = self.dictionary.family_of.get(x.requirement.skill, "")
                skill_tags.update(FAMILY_TAGS.get(family, []))
                skill_tags.add(fold(x.requirement.skill))
        wanted_language = {"english": "en", "spanish": "es"}.get(language)

        def score(cv: CVInfo) -> tuple[int, int]:
            tags = set(cv.focus_tags)
            return 3 * len(tags & role_tags) + len(tags & skill_tags), int(
                cv.language == wanted_language
            )

        best = max(cvs, key=score)  # max keeps the first of equal candidates
        points, _ = score(best)
        if points == 0:
            return None, None
        reasons = []
        if set(best.focus_tags) & role_tags and role:
            reasons.append(f"coincide con el rol ({self.dictionary.label(role)})")
        if set(best.focus_tags) & skill_tags:
            reasons.append("cubre las skills pedidas")
        if wanted_language and best.language == wanted_language:
            reasons.append("está en el idioma de la vacante")
        return best.key, "; ".join(reasons).capitalize() + "."

    def _rationale(self, r: EvaluationResult, cvs: list[CVInfo]) -> str:
        known = [
            x
            for x in r.requirements
            if x.assessment.verdict != "unknown" and x.requirement.category != "other"
        ]
        met = sum(x.assessment.verdict == "met" for x in known)
        partial = sum(x.assessment.verdict == "partial" for x in known)
        parts: list[str] = []
        if r.score is None:
            parts.append("No se encontraron requisitos evaluables: revisala a mano.")
        else:
            parts.append(
                f"Compatibilidad estimada {r.score:g}/100 (confianza {_CONFIDENCE[r.confidence]})."
            )
            parts.append(
                f"Cumplís {met} de {len(known)} requisitos evaluables"
                + (f" y {partial} en parte." if partial else ".")
            )
        must_gaps = [
            x.requirement.text
            for x in r.requirements
            if x.assessment.verdict == "unmet" and x.requirement.kind == "must"
        ]
        if must_gaps:
            parts.append(
                "Excluyentes que faltan: "
                + ", ".join(must_gaps[:5])
                + ("…" if len(must_gaps) > 5 else "")
                + "."
            )
        if r.adjustments:
            adjustments = "; ".join(
                f"{a.points:+g} {a.label.rstrip('.').lower()}" for a in r.adjustments
            )
            parts.append(f"Ajustes: {adjustments}.")
        if not r.sections_found:
            parts.append("La vacante no separa los requisitos: se leyó el texto completo.")
        if r.recommended_cv:
            label = next((cv.label for cv in cvs if cv.key == r.recommended_cv), r.recommended_cv)
            parts.append(f"CV sugerido: {label}.")
        parts.append(f"Recomendación: {_RECOMMENDATION[r.recommendation]}.")
        return " ".join(parts)


_CONFIDENCE = {"high": "alta", "medium": "media", "low": "baja"}
_RECOMMENDATION = {
    "apply": "postularte",
    "consider": "evaluarla con más detalle",
    "skip": "no priorizarla",
}


def posting_facts(p) -> PostingFacts:
    """Build the engine input from a `JobPosting` row (or anything with the same fields)."""
    return PostingFacts(
        title=p.title,
        company=(p.company.name if getattr(p, "company", None) else None) or p.company_name_raw,
        location=p.location,
        work_mode=p.work_mode,
        description=p.description,
        seniority=p.seniority,
        salary_min=Decimal(p.salary_min) if p.salary_min is not None else None,
        salary_max=Decimal(p.salary_max) if p.salary_max is not None else None,
        salary_currency=p.salary_currency,
        salary_period=p.salary_period,
    )
