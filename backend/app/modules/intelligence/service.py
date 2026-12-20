"""Career Intelligence use case: one summary of the analyzed postings."""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.modules.intelligence.repository import IntelligenceRepository
from app.modules.intelligence.schemas import (
    GapOut,
    IntelligenceOut,
    RoleFitOut,
    Scope,
    SkillDemandOut,
    WorkModeOut,
)
from app.modules.matching.dictionary import Dictionary
from app.modules.matching.service import MatchingService

NO_ROLE = "Sin rol identificado"
# An average of fewer postings than this says little: such roles are listed after the rest.
SMALL_SAMPLE = 3


def _round(value: Decimal | float | None) -> float | None:
    return None if value is None else round(float(value), 1)


class IntelligenceService:
    def __init__(self, session: Session, dictionary: Dictionary | None = None) -> None:
        self.repo = IntelligenceRepository(session)
        self._dictionary = dictionary
        self._session = session

    @property
    def dictionary(self) -> Dictionary:
        if self._dictionary is None:  # role labels come from matching's versioned config
            self._dictionary = MatchingService(self._session).engine.dictionary
        return self._dictionary

    def summary(self, scope: Scope = "open", limit: int = 15) -> IntelligenceOut:
        population = self.repo.population(scope)
        analyzed = population["analyzed"]

        def share(n: int) -> float:
            return round(n / analyzed, 3) if analyzed else 0.0

        roles = [
            RoleFitOut(
                role_family=r.key,
                label=self.dictionary.label(r.key) if r.key else NO_ROLE,
                postings=r.postings,
                avg_score=_round(r.avg_score),
                max_score=_round(r.max_score),
                high=r.high,
            )
            for r in self.repo.role_fit(scope)
        ]
        # Best average first among roles with enough postings, then small samples, then
        # "no role" (it mixes unrelated postings).
        roles.sort(
            key=lambda r: (
                r.role_family is None,
                r.postings < SMALL_SAMPLE,
                -(r.avg_score or 0),
                -r.postings,
            )
        )

        work_modes = sorted(
            (
                WorkModeOut(
                    work_mode=w.key,
                    postings=w.postings,
                    share=share(w.postings),
                    avg_score=_round(w.avg_score),
                    high=w.high,
                )
                for w in self.repo.work_mode_fit(scope)
            ),
            key=lambda w: (-w.postings, w.work_mode),
        )

        return IntelligenceOut(
            scope=scope,
            **population,
            skills=[
                SkillDemandOut(
                    skill=s.skill,
                    postings=s.postings,
                    share=share(s.postings),
                    must=s.must,
                    met=s.met,
                    partial=s.partial,
                    unmet=s.unmet,
                    unknown=s.unknown,
                )
                for s in self.repo.skill_demand(scope, limit)
            ],
            gaps=[
                GapOut.model_validate(g, from_attributes=True)
                for g in self._gaps("unmet", scope, limit)
            ],
            to_improve=[
                GapOut.model_validate(g, from_attributes=True)
                for g in self._gaps("partial", scope, limit)
            ],
            roles=roles,
            work_modes=work_modes,
        )

    def _gaps(self, verdict: str, scope: Scope, limit: int):
        return self.repo.requirements_with(verdict, scope, limit)
