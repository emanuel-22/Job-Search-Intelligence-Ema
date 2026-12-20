"""Career Intelligence API contracts."""

from typing import Literal

from pydantic import BaseModel, Field

from app.modules.discovery.schemas import WorkMode

# "open": postings still open (the default); "all": also discarded and closed ones.
Scope = Literal["open", "all"]
RequirementCategory = Literal["skill", "experience", "language", "education", "other"]


class SkillDemandOut(BaseModel):
    skill: str
    postings: int = Field(description="Analyzed postings that ask for it.")
    share: float = Field(description="postings / analyzed, 0..1.")
    must: int = Field(description="Postings where it is a must-have.")
    met: int
    partial: int
    unmet: int
    unknown: int


class GapOut(BaseModel):
    label: str
    category: RequirementCategory
    postings: int
    must: int = Field(description="Postings where it is a must-have.")


class RoleFitOut(BaseModel):
    role_family: str | None
    label: str
    postings: int
    avg_score: float | None
    max_score: float | None
    high: int = Field(description="Postings with high priority.")


class WorkModeOut(BaseModel):
    work_mode: WorkMode
    postings: int
    share: float
    avg_score: float | None
    high: int


class IntelligenceOut(BaseModel):
    scope: Scope
    analyzed: int = Field(description="Postings with a completed evaluation in the scope.")
    excluded: int = Field(description="Evaluated but excluded by a hard filter: not counted.")
    unscored: int = Field(description="Postings in the scope without an evaluation yet.")
    profile_versions: list[int] = Field(description="Profile versions the evaluations used.")
    skills: list[SkillDemandOut]
    gaps: list[GapOut] = Field(description="Requirements I do not meet, by how often.")
    to_improve: list[GapOut] = Field(description="Requirements I meet only partially.")
    roles: list[RoleFitOut]
    work_modes: list[WorkModeOut]
