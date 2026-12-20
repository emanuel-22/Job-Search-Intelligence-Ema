"""Matching API contracts (Pydantic v2).

Two groups:
- What the API returns (evaluations, scores, ranking) and accepts (evaluate requests).
- The *assisted* provider contract (ADR-0017): the JSON an external assistant must return.
  It is untrusted input, so it is validated strictly (`extra="forbid"`, bounded sizes) and
  then checked against the posting text and the profile before anything is stored.
"""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.discovery.schemas import PostingSummaryOut

Verdict = Literal["met", "partial", "unmet", "unknown"]
Kind = Literal["must", "nice"]
Category = Literal["skill", "experience", "language", "education", "other"]
Priority = Literal["high", "medium", "low", "excluded"]
Recommendation = Literal["apply", "consider", "skip"]
Confidence = Literal["high", "medium", "low"]
AssistedTool = Literal["claude", "chatgpt", "gemini", "other"]

MAX_BATCH = 500


class StrictIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# --- evaluate ---
class EvaluateIn(StrictIn):
    force: bool = Field(
        default=False, description="Re-evaluate even if the stored evaluation is current."
    )
    posting_ids: list[uuid.UUID] | None = Field(default=None, max_length=MAX_BATCH)


class EvaluateSummaryOut(BaseModel):
    candidates: int
    evaluated: int
    current: int = Field(description="Skipped: their evaluation was already current.")
    excluded: int
    discarded: int = Field(description="Excluded postings moved to 'discarded' by a filter.")
    restored: int = Field(
        description="Filter discards undone because the filter no longer applies."
    )
    kept_by_user: int = Field(description="Excluded, but the user restored them before.")
    profile_version: int


# --- evaluation detail ---
class EvidenceOut(BaseModel):
    key: str
    label: str


class RequirementOut(BaseModel):
    position: int
    text: str
    kind: Kind
    category: Category
    skill: str | None
    quote: str | None
    verdict: Verdict
    evidence: list[EvidenceOut]
    note: str | None
    implicit: bool
    degraded: bool


class AdjustmentOut(BaseModel):
    key: str
    label: str
    points: float


class ExclusionOut(BaseModel):
    reason: str
    detail: str


class CVRefOut(BaseModel):
    key: str
    label: str


class EvaluationOut(BaseModel):
    posting_id: uuid.UUID
    status: Literal["completed", "excluded"]
    score: float | None
    base_score: float | None
    priority: Priority
    recommendation: Recommendation
    confidence: Confidence
    role_family: str | None
    role_label: str | None
    recommended_cv: CVRefOut | None
    cv_reason: str | None
    rationale: str
    posting_language: str
    sections_found: bool
    exclusions: list[ExclusionOut]
    adjustments: list[AdjustmentOut]
    transferable: list[str]
    gaps: list[str]
    requirements: list[RequirementOut]
    extractor: str
    evaluated_at: datetime
    profile_version: int
    scoring_version: int
    current: bool = Field(
        description="False if the posting, profile or configuration changed since."
    )


class ScoreOut(BaseModel):
    posting_id: uuid.UUID
    status: Literal["completed", "excluded"]
    score: float | None
    priority: Priority
    recommendation: Recommendation
    confidence: Confidence
    extractor: str
    current: bool


class RankingItemOut(BaseModel):
    posting: PostingSummaryOut
    evaluation: ScoreOut


class RankingOut(BaseModel):
    items: list[RankingItemOut]
    total: int


# --- assisted provider: export ---
class AssistedExportIn(StrictIn):
    posting_ids: list[uuid.UUID] | None = Field(default=None, max_length=20)
    limit: int = Field(default=5, ge=1, le=20)


class AssistedPackageOut(BaseModel):
    package_version: str
    profile_version: int
    posting_ids: list[uuid.UUID]
    prompt: str = Field(description="Paste this whole text into Claude, ChatGPT or Gemini.")


# --- assisted provider: the assistant's answer (untrusted) ---
class AssistedRequirement(StrictIn):
    text: str = Field(min_length=1, max_length=300)
    kind: Kind
    category: Category
    quote: str = Field(min_length=1, max_length=500)
    skill: str | None = Field(default=None, max_length=100)
    verdict: Verdict
    evidence: list[str] = Field(default=[], max_length=20)
    note: str | None = Field(default=None, max_length=500)


class AssistedPostingResult(StrictIn):
    posting_id: uuid.UUID
    requirements: list[AssistedRequirement] = Field(max_length=60)


class AssistedResponse(StrictIn):
    package_version: str = Field(max_length=32)
    profile_version: int
    evaluations: list[AssistedPostingResult] = Field(min_length=1, max_length=20)


class AssistedImportIn(StrictIn):
    tool: AssistedTool
    response: str = Field(min_length=2, max_length=500_000, description="The assistant's JSON.")


class AssistedRejectedOut(BaseModel):
    posting_id: uuid.UUID | None
    error: str


class AssistedImportOut(BaseModel):
    imported: list[ScoreOut]
    degraded: int = Field(description="Requirements downgraded to 'unknown' by validation.")
    rejected: list[AssistedRejectedOut]
