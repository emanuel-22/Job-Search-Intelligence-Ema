"""Profile contracts (Pydantic v2).

`ProfileDocument` is the single source of truth for the professional profile. It is what the
user reviews/edits (as YAML or through the UI) and what each evaluation snapshots as a version.
Validation here enforces the "never invent" rule structurally: every skill must point to
evidence (an experience, education or certification key) that exists in the same document.
"""

from datetime import datetime
from decimal import Decimal
from pathlib import PurePosixPath
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
    model_validator,
)

Key = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")]
YearMonth = Annotated[str, StringConstraints(pattern=r"^\d{4}(-(0[1-9]|1[0-2]))?$")]
WorkMode = Literal["remote", "hybrid", "onsite", "unknown"]
SourceKind = Literal[
    "cv_file", "linkedin_export", "website", "certificates_url", "platform_profile", "other"
]


def _check_private_path(value: str | None) -> str | None:
    """Personal files must stay inside data/private: reject absolute paths and '..'."""
    if value is None:
        return None
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError("file_path must be relative to data/private and cannot contain '..'")
    return value


class StrictModel(BaseModel):
    """Rejects unknown fields so typos in the YAML are reported instead of silently ignored."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Basics(StrictModel):
    full_name: str = Field(min_length=1, max_length=200)
    headline: str | None = None
    summary: str | None = None
    location: str | None = None
    email: str | None = None
    phone: str | None = None
    website_url: HttpUrl | None = None
    linkedin_url: HttpUrl | None = None


class Experience(StrictModel):
    key: Key
    company: str
    role: str
    location: str | None = None
    work_mode: WorkMode = "unknown"
    start: YearMonth
    end: YearMonth | None = None
    is_current: bool = False
    description: str | None = None
    achievements: list[str] = []
    skills: list[str] = []
    source_keys: list[Key] = []

    @model_validator(mode="after")
    def _consistent_dates(self) -> "Experience":
        if self.is_current and self.end is not None:
            raise ValueError(f"experience '{self.key}': a current position cannot have an end")
        if self.end is not None and self.end < self.start:  # YYYY-MM sorts lexicographically
            raise ValueError(f"experience '{self.key}': end is before start")
        return self


class Education(StrictModel):
    key: Key
    institution: str
    degree: str
    field: str | None = None
    status: Literal["completed", "in_progress", "unknown"] = "unknown"
    start: YearMonth | None = None
    end: YearMonth | None = None
    notes: str | None = None
    source_keys: list[Key] = []


class Certification(StrictModel):
    key: Key
    name: str
    issuer: str
    platform: str | None = None
    category: str | None = None
    issued: YearMonth | None = None
    credential_url: HttpUrl | None = None
    source_keys: list[Key] = []


class Language(StrictModel):
    name: str
    level: Literal["A1", "A2", "B1", "B2", "C1", "C2", "native", "unknown"] = "unknown"
    notes: str | None = None


class Skill(StrictModel):
    name: str
    category: Literal["technical", "tool", "methodology", "soft", "domain"] = "technical"
    level: int | None = Field(default=None, ge=1, le=5)
    evidence: list[Key] = Field(
        default=[], description="Keys of experience, education or certifications that back it."
    )


class SalaryAmount(StrictModel):
    amount: Decimal = Field(ge=0)
    currency: str = Field(pattern=r"^[A-Z]{3}$")
    period: Literal["monthly", "yearly"] = "monthly"


class Preferences(StrictModel):
    target_roles: list[str] = []
    seniority: list[str] = []
    work_modes: list[WorkMode] = []
    allowed_locations: list[str] = []
    relocation: bool | None = None
    min_salary: Decimal | None = Field(default=None, ge=0)
    target_salary: Decimal | None = Field(default=None, ge=0)
    salary_currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    salary_period: Literal["monthly", "yearly"] | None = None
    alternative_min_salaries: list[SalaryAmount] = Field(
        default=[],
        description="Minimums in other currencies (e.g. USD), compared without exchange rates.",
    )
    excluded_companies: list[str] = []
    excluded_keywords: list[str] = []
    north_star: str | None = Field(
        default=None, description="Professional goal used for the 'alignment' scoring adjustment."
    )


class ProfileDocument(StrictModel):
    schema_version: Literal[1] = 1
    basics: Basics
    experience: list[Experience] = []
    education: list[Education] = []
    certifications: list[Certification] = []
    languages: list[Language] = []
    skills: list[Skill] = []
    preferences: Preferences = Preferences()
    review_notes: list[str] = Field(
        default=[], description="Open questions to resolve during manual review."
    )

    def item_keys(self) -> set[str]:
        return {i.key for i in (*self.experience, *self.education, *self.certifications)}

    def referenced_source_keys(self) -> set[str]:
        items = (*self.experience, *self.education, *self.certifications)
        return {key for item in items for key in item.source_keys}

    @model_validator(mode="after")
    def _references_are_consistent(self) -> "ProfileDocument":
        keys = [i.key for i in (*self.experience, *self.education, *self.certifications)]
        duplicates = sorted({k for k in keys if keys.count(k) > 1})
        if duplicates:
            raise ValueError(f"duplicated item keys: {duplicates}")
        known = set(keys)
        for skill in self.skills:
            missing = sorted(set(skill.evidence) - known)
            if missing:
                raise ValueError(f"skill '{skill.name}' references unknown evidence: {missing}")
        return self


class SourceIn(StrictModel):
    key: Key
    kind: SourceKind
    label: str = Field(min_length=1, max_length=200)
    url: HttpUrl | None = None
    file_path: str | None = Field(
        default=None, description="Path relative to data/private (never outside of it)."
    )
    notes: str | None = None

    @field_validator("file_path")
    @classmethod
    def _inside_private_dir(cls, value: str | None) -> str | None:
        return _check_private_path(value)

    @model_validator(mode="after")
    def _exactly_one_location(self) -> "SourceIn":
        if (self.url is None) == (self.file_path is None):
            raise ValueError("a source needs exactly one of 'url' or 'file_path'")
        return self


class SourceOut(SourceIn):
    model_config = ConfigDict(from_attributes=True)

    last_imported_at: datetime | None = None


class CVDocumentIn(StrictModel):
    key: Key
    label: str
    file_path: str
    language: Literal["es", "en"] = "es"
    focus_tags: list[str] = []

    @field_validator("file_path")
    @classmethod
    def _inside_private_dir(cls, value: str) -> str:
        return _check_private_path(value)


class CVDocumentOut(CVDocumentIn):
    model_config = ConfigDict(from_attributes=True)


class ProfileImportFile(StrictModel):
    """Format of `data/private/profile/profile.yaml`: the profile plus its sources and base CVs."""

    profile: ProfileDocument
    sources: list[SourceIn] = []
    cv_documents: list[CVDocumentIn] = []

    @model_validator(mode="after")
    def _source_keys_exist(self) -> "ProfileImportFile":
        missing = sorted(self.profile.referenced_source_keys() - {s.key for s in self.sources})
        if missing:
            raise ValueError(f"profile references unknown sources: {missing}")
        return self


class ProfileUpdate(StrictModel):
    document: ProfileDocument
    change_note: str | None = None


class ProfileOut(BaseModel):
    version: int
    updated_at: datetime
    document: ProfileDocument
    sources: list[SourceOut]
    cv_documents: list[CVDocumentOut]


class ProfileVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    version: int
    change_note: str | None
    created_at: datetime
