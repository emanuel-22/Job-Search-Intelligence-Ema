"""Matching persistence (see docs/DATA_MODEL.md, "Matching").

- `evaluations`: the latest evaluation of each posting (one row per posting). It records the
  inputs it was computed from (content hash, profile version, scoring/dictionary/extractor
  versions), so "is it still current?" is a plain comparison and a re-evaluation is only done
  when one of them changed (CA-MATCH-1: same inputs -> same score).
- `requirement_assessments`: each requirement found in the posting with its verdict and the
  profile evidence keys that support it (explainability).

Requirements are stored together with their assessment instead of in a separate
`job_requirements` table: with one evaluation per posting both always change together.
"""

import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String, Text
from sqlalchemy import text as sql
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

EVALUATION_STATUSES = ("completed", "excluded")
PRIORITIES = ("high", "medium", "low", "excluded")
RECOMMENDATIONS = ("apply", "consider", "skip")
CONFIDENCES = ("high", "medium", "low")
VERDICTS = ("met", "partial", "unmet", "unknown")
KINDS = ("must", "nice")
CATEGORIES = ("skill", "experience", "language", "education", "other")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Evaluation(Base):
    __tablename__ = "evaluations"
    __table_args__ = (
        CheckConstraint(_in("status", EVALUATION_STATUSES), name="status_allowed"),
        CheckConstraint(_in("priority", PRIORITIES), name="priority_allowed"),
        CheckConstraint(_in("recommendation", RECOMMENDATIONS), name="recommendation_allowed"),
        CheckConstraint(_in("confidence", CONFIDENCES), name="confidence_allowed"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    job_posting_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("job_postings.id", ondelete="CASCADE"), unique=True
    )
    # Inputs (freshness key).
    posting_content_hash: Mapped[str] = mapped_column(String(64))
    profile_version: Mapped[int]
    scoring_version: Mapped[int]
    skills_version: Mapped[int]
    extractor: Mapped[str] = mapped_column(String(64))  # "rules" | "assisted:<tool>"
    extractor_version: Mapped[str] = mapped_column(String(32))
    # Results.
    status: Mapped[str] = mapped_column(String(16))
    score: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    base_score: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    priority: Mapped[str] = mapped_column(String(16))
    recommendation: Mapped[str] = mapped_column(String(16))
    confidence: Mapped[str] = mapped_column(String(16))
    role_family: Mapped[str | None] = mapped_column(String(64))
    recommended_cv_key: Mapped[str | None] = mapped_column(String(64))
    cv_reason: Mapped[str | None] = mapped_column(Text)
    rationale: Mapped[str] = mapped_column(Text)
    posting_language: Mapped[str] = mapped_column(String(16), server_default="unknown")
    sections_found: Mapped[bool] = mapped_column(server_default=sql("false"))
    exclusions: Mapped[list] = mapped_column(JSONB, server_default=sql("'[]'::jsonb"))
    adjustments: Mapped[list] = mapped_column(JSONB, server_default=sql("'[]'::jsonb"))
    transferable: Mapped[list] = mapped_column(JSONB, server_default=sql("'[]'::jsonb"))
    gaps: Mapped[list] = mapped_column(JSONB, server_default=sql("'[]'::jsonb"))
    evaluated_at: Mapped[datetime]

    requirements: Mapped[list["RequirementAssessment"]] = relationship(
        order_by="RequirementAssessment.position",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class RequirementAssessment(Base):
    __tablename__ = "requirement_assessments"
    __table_args__ = (
        CheckConstraint(_in("verdict", VERDICTS), name="verdict_allowed"),
        CheckConstraint(_in("kind", KINDS), name="kind_allowed"),
        CheckConstraint(_in("category", CATEGORIES), name="category_allowed"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    evaluation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("evaluations.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    text: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(8))
    category: Mapped[str] = mapped_column(String(16))
    skill: Mapped[str | None] = mapped_column(String(100))
    quote: Mapped[str | None] = mapped_column(Text)
    verdict: Mapped[str] = mapped_column(String(8))
    evidence: Mapped[list[str]] = mapped_column(ARRAY(String(100)), default=list)
    note: Mapped[str | None] = mapped_column(Text)
    implicit: Mapped[bool] = mapped_column(server_default=sql("false"))
    # An external extractor's verdict that failed validation (unknown quote or evidence) and
    # was downgraded to "unknown" (anti-hallucination, CA-EVAL-3).
    degraded: Mapped[bool] = mapped_column(server_default=sql("false"))
