"""Matching configuration: `config/scoring.yaml` (weights) and `config/skills.yaml` (dictionary).

Both files are versioned. Every evaluation stores the versions it used, so changing a weight
or an alias makes the stored evaluations stale and they are recomputed (CA-MATCH-1 holds for
a given pair of versions).
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

CONFIG_DIR = Path(__file__).resolve().parents[3] / "config"
Kind = Literal["must", "nice"]
Category = Literal["skill", "experience", "language", "education", "other"]
CEFR = Literal["A1", "A2", "B1", "B2", "C1", "C2"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Weights(_Strict):
    kind: dict[Kind, float]
    category: dict[Category, float]


class Adjustments(_Strict):
    role_match: float = 0
    north_star_alignment: float = 0
    north_star_misalignment: float = 0
    seniority_below: float = 0
    seniority_above: float = 0
    relocation_required: float = 0
    salary_below_target: float = 0


class RedFlag(_Strict):
    key: str
    label: str
    penalty: float
    patterns: list[str] = []
    min_years_for_junior: int | None = None


class Coverage(_Strict):
    min_known_ratio: float = Field(ge=0, le=1)
    high_known_ratio: float = Field(ge=0, le=1)


class PriorityThresholds(_Strict):
    high: float
    medium: float


class ApplyRule(_Strict):
    min_score: float
    max_unmet_must: int


class ConsiderRule(_Strict):
    min_score: float


class RecommendationRules(_Strict):
    apply: ApplyRule
    consider: ConsiderRule


class ScoringConfig(_Strict):
    version: int
    weights: Weights
    verdicts: dict[Literal["met", "partial", "unmet"], float]
    adjustments: Adjustments
    red_flags: list[RedFlag] = []
    coverage: Coverage
    priority_thresholds: PriorityThresholds
    recommendation: RecommendationRules
    implicit_english_level: CEFR | None = "B2"
    experience_partial_ratio: float = Field(default=0.6, gt=0, le=1)

    @model_validator(mode="after")
    def _thresholds_ordered(self) -> "ScoringConfig":
        if self.priority_thresholds.medium > self.priority_thresholds.high:
            raise ValueError("priority_thresholds.medium must not exceed high")
        return self


class SkillEntry(_Strict):
    family: str
    aliases: list[str] = Field(min_length=1)


class RoleFamily(_Strict):
    label: str
    title_patterns: list[str] = Field(min_length=1)
    goal_keywords: list[str] = []
    cv_tags: list[str] = []


class SkillsConfig(_Strict):
    version: int
    skills: dict[str, SkillEntry]
    roles: dict[str, RoleFamily]


@lru_cache
def load_scoring(path: Path | None = None) -> ScoringConfig:
    data = yaml.safe_load((path or CONFIG_DIR / "scoring.yaml").read_text(encoding="utf-8"))
    return ScoringConfig.model_validate(data)


@lru_cache
def load_skills(path: Path | None = None) -> SkillsConfig:
    data = yaml.safe_load((path or CONFIG_DIR / "skills.yaml").read_text(encoding="utf-8"))
    return SkillsConfig.model_validate(data)
