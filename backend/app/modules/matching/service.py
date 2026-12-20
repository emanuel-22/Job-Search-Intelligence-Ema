"""Matching use cases: evaluate postings against the profile, read evaluations and the ranking.

Flow of `evaluate_pending()`:
1. Candidates: open postings, plus postings discarded by matching's own filters.
2. Skip those whose stored evaluation is still *current*: same posting content, profile
   version, scoring/dictionary versions and (for rules) extractor version. The engine is
   deterministic, so re-computing would give the same result (CA-MATCH-1).
3. Evaluate with the rule engine (or re-score an assisted evaluation from its stored
   verdicts, so an external assistant's work is not lost when only the weights change).
4. Excluded postings get a reversible discard through Discovery (`filter_*` reason,
   `rule_ref="matching:<reason>"`); one the user restored is never discarded again. When a
   filter stops applying (preferences changed), matching undoes its own discard.

Nothing here makes network calls: the rule engine is local and the assisted provider only
produces text for the user to copy (CA-PRIV-1).
"""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import Clock, SystemClock
from app.core.errors import ConflictError, NotFoundError
from app.modules.discovery.models import JobPosting
from app.modules.discovery.repository import DiscoveryRepository
from app.modules.discovery.service import DiscoveryService, posting_summary
from app.modules.matching.assess import Assessment, ProfileFacts
from app.modules.matching.config import ScoringConfig, SkillsConfig, load_scoring, load_skills
from app.modules.matching.engine import (
    RULES_VERSION,
    CVInfo,
    EvaluationResult,
    MatchingEngine,
    posting_facts,
)
from app.modules.matching.extract import Extraction, Requirement, detect_language, years_of
from app.modules.matching.models import Evaluation, RequirementAssessment
from app.modules.matching.repository import MATCHING_RULE_PREFIX, MatchingRepository
from app.modules.matching.schemas import (
    AdjustmentOut,
    CVRefOut,
    EvaluateSummaryOut,
    EvaluationOut,
    EvidenceOut,
    ExclusionOut,
    RankingItemOut,
    RankingOut,
    RequirementOut,
    ScoreOut,
)
from app.modules.profile.models import CVDocument, Profile
from app.modules.profile.schemas import ProfileDocument


@dataclass
class ProfileContext:
    """Everything an evaluation needs from the profile, loaded once per batch."""

    document: ProfileDocument
    version: int
    cvs: list[CVInfo]
    facts: ProfileFacts
    today: date


class MatchingService:
    def __init__(
        self,
        session: Session,
        clock: Clock | None = None,
        scoring: ScoringConfig | None = None,
        skills: SkillsConfig | None = None,
    ) -> None:
        self.session = session
        self.clock = clock or SystemClock()
        self.repo = MatchingRepository(session)
        self.scoring = scoring or load_scoring()
        self.skills = skills or load_skills()
        self.engine = MatchingEngine(self.scoring, self.skills)
        self.discovery = DiscoveryService(session, clock=self.clock)

    # --- profile ---
    def context(self) -> ProfileContext:
        profile = self.session.scalar(select(Profile))
        if profile is None:
            raise ConflictError("a profile is required to evaluate postings")
        document = ProfileDocument.model_validate(profile.document)
        cvs = [
            CVInfo(c.key, c.label, c.language, tuple(c.focus_tags))
            for c in self.session.scalars(select(CVDocument).order_by(CVDocument.key))
        ]
        today = self.clock.now().date()
        return ProfileContext(
            document, profile.current_version, cvs, self.engine.facts(document, today), today
        )

    # --- evaluate ---
    def evaluate_pending(
        self, force: bool = False, posting_ids: list[uuid.UUID] | None = None
    ) -> EvaluateSummaryOut:
        ctx = self.context()
        candidates = self.repo.candidates(posting_ids)
        stored = self.repo.by_postings([p.id for p in candidates])
        counts = dict(evaluated=0, current=0, excluded=0, discarded=0, restored=0, kept_by_user=0)
        for posting in candidates:
            previous = stored.get(posting.id)
            if previous is not None and not force and self.is_current(previous, posting, ctx):
                counts["current"] += 1
                continue
            result, extractor, version, degraded = self._evaluate(posting, ctx, previous)
            self.store(posting, result, ctx, extractor, version, degraded)
            counts["evaluated"] += 1
            outcome = self.sync_filter_discard(posting, result)
            if result.status == "excluded":
                counts["excluded"] += 1
            if outcome:
                counts[outcome] += 1
        self.session.commit()
        return EvaluateSummaryOut(candidates=len(candidates), profile_version=ctx.version, **counts)

    def is_current(self, ev: Evaluation, posting: JobPosting, ctx: ProfileContext) -> bool:
        return (
            ev.posting_content_hash == posting.content_hash
            and ev.profile_version == ctx.version
            and ev.scoring_version == self.scoring.version
            and ev.skills_version == self.skills.version
            and (ev.extractor != "rules" or ev.extractor_version == RULES_VERSION)
        )

    def _evaluate(
        self, posting: JobPosting, ctx: ProfileContext, previous: Evaluation | None
    ) -> tuple[EvaluationResult, str, str, set[int]]:
        """Rules by default. An assisted evaluation of the same content and profile version
        is re-scored from its stored verdicts (only weights/thresholds changed)."""
        facts = posting_facts(posting)
        if (
            previous is not None
            and previous.extractor.startswith("assisted:")
            and previous.posting_content_hash == posting.content_hash
            and previous.profile_version == ctx.version
            and previous.requirements
        ):
            extraction, assessments = stored_verdicts(previous, posting.description)
            result = self.engine.evaluate(
                facts, ctx.document, ctx.cvs, ctx.today, extraction, assessments, ctx.facts
            )
            degraded = {r.position for r in previous.requirements if r.degraded}
            return result, previous.extractor, previous.extractor_version, degraded
        result = self.engine.evaluate(facts, ctx.document, ctx.cvs, ctx.today, facts=ctx.facts)
        return result, "rules", RULES_VERSION, set()

    def store(
        self,
        posting: JobPosting,
        result: EvaluationResult,
        ctx: ProfileContext,
        extractor: str,
        extractor_version: str,
        degraded: set[int] | None = None,
    ) -> Evaluation:
        degraded = degraded or set()
        evaluation = Evaluation(
            job_posting_id=posting.id,
            posting_content_hash=posting.content_hash,
            profile_version=ctx.version,
            scoring_version=self.scoring.version,
            skills_version=self.skills.version,
            extractor=extractor,
            extractor_version=extractor_version,
            status=result.status,
            score=_decimal(result.score),
            base_score=_decimal(result.base_score),
            priority=result.priority,
            recommendation=result.recommendation,
            confidence=result.confidence,
            role_family=result.role_family,
            recommended_cv_key=result.recommended_cv,
            cv_reason=result.cv_reason,
            rationale=result.rationale,
            posting_language=result.posting_language,
            sections_found=result.sections_found,
            exclusions=[{"reason": e.reason, "detail": e.detail} for e in result.exclusions],
            adjustments=[
                {"key": a.key, "label": a.label, "points": a.points} for a in result.adjustments
            ],
            transferable=result.transferable,
            gaps=result.gaps,
            evaluated_at=self.clock.now(),
            requirements=[
                RequirementAssessment(
                    position=i,
                    text=x.requirement.text[:300],
                    kind=x.requirement.kind,
                    category=x.requirement.category,
                    skill=x.requirement.skill,
                    quote=x.requirement.quote,
                    verdict=x.assessment.verdict,
                    evidence=list(x.assessment.evidence),
                    note=x.assessment.note or None,
                    implicit=x.requirement.implicit,
                    degraded=i in degraded,
                )
                for i, x in enumerate(result.requirements)
            ],
        )
        self.repo.replace(evaluation)
        return evaluation

    def sync_filter_discard(self, posting: JobPosting, result: EvaluationResult) -> str | None:
        """Sync matching's reversible discard with the result; return what changed."""
        active = DiscoveryRepository(self.session).active_discard(posting.id)
        own = active is not None and (active.rule_ref or "").startswith(MATCHING_RULE_PREFIX)
        if result.status != "excluded":
            return (
                "restored"
                if own and self.discovery.revert_rule_discard(posting, MATCHING_RULE_PREFIX)
                else None
            )
        exclusion = result.exclusions[0]
        rule_ref = f"{MATCHING_RULE_PREFIX}{exclusion.reason}"
        if own and active is not None and active.rule_ref == rule_ref:
            return None  # already discarded for this reason
        if own:  # discarded for another filter that no longer applies
            self.discovery.revert_rule_discard(posting, MATCHING_RULE_PREFIX)
        if self.discovery.apply_rule_discard(posting, exclusion.reason, exclusion.detail, rule_ref):
            return "discarded"
        if posting.status == "open":
            return "kept_by_user"
        return None

    # --- queries ---
    def get(self, posting_id: uuid.UUID) -> EvaluationOut | None:
        posting = self.session.get(JobPosting, posting_id)
        if posting is None:
            raise NotFoundError("posting not found")
        evaluation = self.repo.get(posting_id)
        if evaluation is None:
            return None
        return self._out(evaluation, posting, self.context())

    def scores(self, posting_ids: list[uuid.UUID]) -> list[ScoreOut]:
        stored = self.repo.by_postings(posting_ids)
        if not stored:
            return []
        ctx = self.context()
        postings = {
            p.id: p
            for p in self.session.scalars(select(JobPosting).where(JobPosting.id.in_(stored)))
        }
        return [self.score_out(ev, postings[pid], ctx) for pid, ev in stored.items()]

    def ranking(self, limit: int = 50, offset: int = 0) -> RankingOut:
        rows, total = self.repo.ranking(limit, offset)
        ctx = self.context() if rows else None
        reasons = DiscoveryRepository(self.session).active_discard_reasons([p.id for p, _ in rows])
        return RankingOut(
            items=[
                RankingItemOut(
                    posting=posting_summary(p, reasons.get(p.id)),
                    evaluation=self.score_out(ev, p, ctx),
                )
                for p, ev in rows
            ],
            total=total,
        )

    def score_out(
        self, ev: Evaluation, posting: JobPosting, ctx: ProfileContext | None
    ) -> ScoreOut:
        return ScoreOut(
            posting_id=ev.job_posting_id,
            status=ev.status,  # type: ignore[arg-type]
            score=_float(ev.score),
            priority=ev.priority,  # type: ignore[arg-type]
            recommendation=ev.recommendation,  # type: ignore[arg-type]
            confidence=ev.confidence,  # type: ignore[arg-type]
            extractor=ev.extractor,
            current=ctx is not None and self.is_current(ev, posting, ctx),
        )

    def _out(self, ev: Evaluation, posting: JobPosting, ctx: ProfileContext) -> EvaluationOut:
        labels = ctx.facts.labels
        cv_label = next((c.label for c in ctx.cvs if c.key == ev.recommended_cv_key), None)
        return EvaluationOut(
            posting_id=ev.job_posting_id,
            status=ev.status,  # type: ignore[arg-type]
            score=_float(ev.score),
            base_score=_float(ev.base_score),
            priority=ev.priority,  # type: ignore[arg-type]
            recommendation=ev.recommendation,  # type: ignore[arg-type]
            confidence=ev.confidence,  # type: ignore[arg-type]
            role_family=ev.role_family,
            role_label=self.engine.dictionary.label(ev.role_family) if ev.role_family else None,
            recommended_cv=(
                CVRefOut(key=ev.recommended_cv_key, label=cv_label or ev.recommended_cv_key)
                if ev.recommended_cv_key
                else None
            ),
            cv_reason=ev.cv_reason,
            rationale=ev.rationale,
            posting_language=ev.posting_language,
            sections_found=ev.sections_found,
            exclusions=[ExclusionOut(**e) for e in ev.exclusions],
            adjustments=[AdjustmentOut(**a) for a in ev.adjustments],
            transferable=ev.transferable,
            gaps=ev.gaps,
            requirements=[
                RequirementOut(
                    position=r.position,
                    text=r.text,
                    kind=r.kind,  # type: ignore[arg-type]
                    category=r.category,  # type: ignore[arg-type]
                    skill=r.skill,
                    quote=r.quote,
                    verdict=r.verdict,  # type: ignore[arg-type]
                    evidence=[EvidenceOut(key=k, label=labels.get(k, k)) for k in r.evidence],
                    note=r.note,
                    implicit=r.implicit,
                    degraded=r.degraded,
                )
                for r in ev.requirements
            ],
            extractor=ev.extractor,
            evaluated_at=ev.evaluated_at,
            profile_version=ev.profile_version,
            scoring_version=ev.scoring_version,
            current=self.is_current(ev, posting, ctx),
        )


def stored_verdicts(ev: Evaluation, description: str) -> tuple[Extraction, list[Assessment]]:
    """Rebuild the engine input from a stored (assisted) evaluation."""
    requirements = [
        Requirement(
            text=r.text,
            kind=r.kind,  # type: ignore[arg-type]
            category=r.category,  # type: ignore[arg-type]
            quote=r.quote or r.text,
            skill=r.skill,
            years=years_of(r.text) if r.category == "experience" else None,
            implicit=r.implicit,
        )
        for r in ev.requirements
    ]
    assessments = [
        Assessment(r.verdict, tuple(r.evidence), r.note or "")  # type: ignore[arg-type]
        for r in ev.requirements
    ]
    extraction = Extraction(
        requirements=requirements,
        sections_found=ev.sections_found,
        posting_language=detect_language(description),
    )
    return extraction, assessments


def _decimal(value: float | None) -> Decimal | None:
    return None if value is None else Decimal(str(value))


def _float(value: Decimal | None) -> float | None:
    return None if value is None else float(value)
