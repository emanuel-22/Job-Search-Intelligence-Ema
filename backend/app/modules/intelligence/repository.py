"""Career Intelligence aggregates, computed in SQL over the analyzed postings.

"Analyzed" = a posting with a *completed* evaluation (requirements were extracted and
assessed). Excluded evaluations stop at the hard filters, so they have nothing to aggregate.
"""

from typing import Any

from sqlalchemy import Select, distinct, func, select
from sqlalchemy.orm import Session

from app.modules.discovery.models import JobPosting
from app.modules.intelligence.schemas import Scope
from app.modules.matching.models import Evaluation, RequirementAssessment

COMPLETED = "completed"


def _in_scope(stmt: Select, scope: Scope) -> Select:
    return stmt.where(JobPosting.status == "open") if scope == "open" else stmt


class IntelligenceRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _analyzed(self, stmt: Select, scope: Scope) -> Select:
        stmt = stmt.join(JobPosting, JobPosting.id == Evaluation.job_posting_id).where(
            Evaluation.status == COMPLETED
        )
        return _in_scope(stmt, scope)

    def population(self, scope: Scope) -> dict[str, Any]:
        # A Result has keys() (column names), so build the dict from a list of tuples.
        by_status = dict(
            self.session.execute(
                _in_scope(
                    select(Evaluation.status, func.count())
                    .join(JobPosting, JobPosting.id == Evaluation.job_posting_id)
                    .group_by(Evaluation.status),
                    scope,
                )
            )
            .tuples()
            .all()
        )
        unscored = self.session.scalar(
            _in_scope(
                select(func.count())
                .select_from(JobPosting)
                .outerjoin(Evaluation, Evaluation.job_posting_id == JobPosting.id)
                .where(Evaluation.id.is_(None)),
                scope,
            )
        )
        versions = self.session.scalars(
            self._analyzed(select(distinct(Evaluation.profile_version)), scope).order_by(
                Evaluation.profile_version
            )
        )
        return {
            "analyzed": by_status.get(COMPLETED, 0),
            "excluded": by_status.get("excluded", 0),
            "unscored": unscored or 0,
            "profile_versions": list(versions),
        }

    def skill_demand(self, scope: Scope, limit: int) -> list[Any]:
        """Skills of the dictionary asked for, counted once per posting."""
        posting = Evaluation.job_posting_id
        postings = func.count(distinct(posting))

        def by(condition):
            return func.count(distinct(posting)).filter(condition)

        stmt = self._analyzed(
            select(
                RequirementAssessment.skill,
                postings.label("postings"),
                by(RequirementAssessment.kind == "must").label("must"),
                by(RequirementAssessment.verdict == "met").label("met"),
                by(RequirementAssessment.verdict == "partial").label("partial"),
                by(RequirementAssessment.verdict == "unmet").label("unmet"),
                by(RequirementAssessment.verdict == "unknown").label("unknown"),
            ).join(Evaluation, Evaluation.id == RequirementAssessment.evaluation_id),
            scope,
        )
        stmt = (
            stmt.where(RequirementAssessment.skill.is_not(None))
            .group_by(RequirementAssessment.skill)
            .order_by(postings.desc(), RequirementAssessment.skill)
            .limit(limit)
        )
        return list(self.session.execute(stmt))

    def requirements_with(self, verdict: str, scope: Scope, limit: int) -> list[Any]:
        """Requirements with a verdict, grouped by skill (or by their text when no skill)."""
        label = func.coalesce(RequirementAssessment.skill, RequirementAssessment.text)
        postings = func.count(distinct(Evaluation.job_posting_id))
        stmt = self._analyzed(
            select(
                label.label("label"),
                RequirementAssessment.category,
                postings.label("postings"),
                func.count(distinct(Evaluation.job_posting_id))
                .filter(RequirementAssessment.kind == "must")
                .label("must"),
            ).join(Evaluation, Evaluation.id == RequirementAssessment.evaluation_id),
            scope,
        )
        stmt = (
            stmt.where(RequirementAssessment.verdict == verdict)
            .group_by(label, RequirementAssessment.category)
            .order_by(postings.desc(), label)
            .limit(limit)
        )
        return list(self.session.execute(stmt))

    def _fit_by(self, column, scope: Scope) -> list[Any]:
        stmt = self._analyzed(
            select(
                column.label("key"),
                func.count().label("postings"),
                func.avg(Evaluation.score).label("avg_score"),
                func.max(Evaluation.score).label("max_score"),
                func.count().filter(Evaluation.priority == "high").label("high"),
            ),
            scope,
        ).group_by(column)
        return list(self.session.execute(stmt))

    def role_fit(self, scope: Scope) -> list[Any]:
        return self._fit_by(Evaluation.role_family, scope)

    def work_mode_fit(self, scope: Scope) -> list[Any]:
        return self._fit_by(JobPosting.work_mode, scope)
